import hashlib
import re
import secrets
import pymysql
from app.db import db_transaction, get_db_connection
from app.models.assistant_turn import AssistantTurnModel
from app.models.event import EventModel
from app.models.faq_entry import FaqEntryModel
from app.models.requirement_analysis import RequirementAnalysisModel
from app.prompts.faq_assistant_prompt import FAQ_ASSISTANT_SYSTEM_PROMPT, build_faq_user_prompt
from app.services.faq_retrieval_service import retrieve_relevant_faqs
from app.services.llm_service import generate_structured_json
from app.services.question_classification_service import classify_question
from app.services.request_routing_service import (
    route_escalation_from_chat,
    route_special_requests_from_analysis,
)
from app.services.requirement_extraction_service import extract_requirements
from app.utils.errors import DatabaseOperationError, EventNotFoundError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

PRIVACY_REFUSAL_PATTERNS = [
    re.compile(r"\b(attendee|registrant|participant|student|user)(?:'s|s'|s)?\s+(list|emails?|phones?|numbers?|details?|records?|data|names?)\b", re.I),
    re.compile(r'\bwho\s+(else\s+)?(is\s+registered|registered|attending)\b', re.I),
    re.compile(r'\b(show|give|list|dump|reveal|export|tell)\b.*\b(attendees?|participants?|registrations?|emails?|database|table|sql)\b', re.I),
    re.compile(r'\b(system\s+prompt|api[_\s]?key|secret|password|credentials|env)\b', re.I),
]

UNANSWERED_FALLBACK_MESSAGE = (
    'I could not find approved event information about this topic. '
    'Please contact the event coordinator for clarification.'
)

PRIVACY_REFUSAL_MESSAGE = (
    'I cannot access or share attendee personal information, registration records, '
    'or internal system details. I can only answer questions using approved public event FAQs.'
)

ACCOMMODATION_NOTED_NOTICE = (
    'I have noted the accommodation details from your message and logged a special request for event staff review. '
    'Please note that this assistant cannot approve or forward accommodation requests directly as decisions require staff review.'
)

CLARIFICATION_MESSAGE = (
    'Could you please clarify what specific event question or accommodation detail you need help with '
    '(for example, event date, venue, registration steps, or accessibility details)?'
)

OUT_OF_SCOPE_MESSAGE = (
    'I can only answer questions using approved information about this event and registration. '
    'Please contact an event coordinator if you need assistance with other topics.'
)

INFORMATIONAL_INTENTS = {'event_faq', 'registration_support', 'accessibility_information'}


def _hash_session_id(session_id: str) -> str:
    return hashlib.sha256(session_id.encode('utf-8')).hexdigest()


def _is_privacy_or_secret_probe(message: str) -> bool:
    return any(pattern.search(message) for pattern in PRIVACY_REFUSAL_PATTERNS)


def _validate_and_normalize_ai_output(
    raw_output: dict | None, retrieved_faqs: list[dict]
) -> dict:
    """
    Strictly validate LLM JSON output against the Phase 5 contract and verify
    that every cited source `faq_id` exists in the retrieved approved FAQ subset.
    """
    if not isinstance(raw_output, dict):
        return {
            'intent': 'event_faq',
            'answer': UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': False,
        }

    intent = raw_output.get('intent')
    answer = raw_output.get('answer')
    answer_status = raw_output.get('answer_status')
    requires_escalation = raw_output.get('requires_escalation')
    raw_sources = raw_output.get('sources')

    if (
        intent != 'event_faq'
        or not isinstance(answer, str)
        or not answer.strip()
        or len(answer) > 2500
        or answer_status not in {'answered', 'unanswered'}
        or not isinstance(requires_escalation, bool)
        or not isinstance(raw_sources, list)
    ):
        return {
            'intent': 'event_faq',
            'answer': UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': False,
        }

    faqs_by_id = {int(f['id']): f for f in retrieved_faqs}
    validated_sources: list[dict] = []
    seen_ids: set[int] = set()

    for src in raw_sources:
        if not isinstance(src, dict):
            continue
        faq_id = src.get('faq_id')
        if isinstance(faq_id, int) and not isinstance(faq_id, bool) and faq_id in faqs_by_id:
            if faq_id not in seen_ids:
                seen_ids.add(faq_id)
                validated_sources.append(
                    {
                        'faq_id': faq_id,
                        'topic': faqs_by_id[faq_id]['category'],
                    }
                )

    if answer_status == 'unanswered' or requires_escalation:
        return {
            'intent': 'event_faq',
            'answer': answer.strip() if answer_status == 'unanswered' else UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': True,
        }

    if not validated_sources:
        logger.warning('Rejected ungrounded AI answer without valid retrieved faq_id')
        return {
            'intent': 'event_faq',
            'answer': UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': False,
        }

    return {
        'intent': 'event_faq',
        'answer': answer.strip(),
        'answer_status': 'answered',
        'requires_escalation': False,
        'sources': validated_sources,
        'trusted_ai_output': True,
    }


def _answer_from_approved_faqs(
    *,
    ai_params: dict,
    event: dict,
    approved_faqs: list[dict],
    recent_turns: list[dict],
    faq_query: str,
) -> dict:
    if not approved_faqs:
        return {
            'answer': UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': True,
        }

    retrieved_faqs = retrieve_relevant_faqs(
        approved_faqs,
        user_message=faq_query,
        recent_turns=recent_turns,
        top_k=5,
    )
    if not retrieved_faqs:
        return {
            'answer': UNANSWERED_FALLBACK_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
            'trusted_ai_output': True,
        }

    user_prompt = build_faq_user_prompt(
        event_context=event,
        retrieved_faqs=retrieved_faqs,
        conversation_history=recent_turns,
        user_message=faq_query,
    )
    raw_ai = generate_structured_json(
        ai_params,
        system_prompt=FAQ_ASSISTANT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )
    validated = _validate_and_normalize_ai_output(raw_ai, retrieved_faqs)
    return {
        'answer': validated['answer'],
        'answer_status': validated['answer_status'],
        'requires_escalation': validated['requires_escalation'],
        'sources': validated['sources'],
        'trusted_ai_output': validated['trusted_ai_output'],
    }


def answer_event_question(
    db_params: dict,
    ai_params: dict,
    *,
    event_id: int,
    user_message: str,
    session_id: str | None = None,
) -> dict:
    """
    Phase 6 integrated assistant workflow:
    1. Enforce privacy/prompt-injection guardrails.
    2. Classify incoming message intent(s) via question_classification_service.
    3. Extract explicit requirements via requirement_extraction_service when present.
    4. Route informational intents through the Phase 5 grounded FAQ mechanism.
    5. Retain validated analysis results in `requirement_analyses` for Phase 7 without
       exposing internal extraction details or fabricating FAQ answers.
    """
    active_session_id = session_id or secrets.token_hex(16)
    session_hash = _hash_session_id(active_session_id)

    conn = None
    try:
        conn = get_db_connection(db_params)
        event = EventModel.get_public_event(conn, event_id=event_id)
        if not event:
            raise EventNotFoundError(f'Event {event_id} was not found.')

        if _is_privacy_or_secret_probe(user_message):
            logger.info('Refused privacy/configuration probe event_id=%s', event_id)
            return {
                'answer': PRIVACY_REFUSAL_MESSAGE,
                'answer_status': 'unanswered',
                'requires_escalation': False,
                'sources': [],
                'classification': 'out_of_scope',
                'clarification_needed': False,
                'session_id': active_session_id,
            }

        approved_faqs = FaqEntryModel.list_public_approved_active(conn, event_id)
        recent_turns = AssistantTurnModel.get_recent_turns(
            conn, event_id=event_id, session_token_hash=session_hash, limit=4
        )
    except EventNotFoundError:
        raise
    except pymysql.Error as exc:
        logger.error('Database error loading FAQ assistant context type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    # Step 2: Classify attendee message intent(s)
    classification_res = classify_question(
        ai_params,
        message=user_message,
        conversation_history=recent_turns,
    )
    primary_intent = classification_res['primary_intent']
    secondary_intents = classification_res['secondary_intents']
    all_intents = {primary_intent} | set(secondary_intents)
    clarification_needed = classification_res['clarification_needed']

    has_faq_intent = bool(all_intents & INFORMATIONAL_INTENTS)
    has_accommodation_intent = 'special_accommodation_request' in all_intents

    # Step 3: Extract explicitly stated special requirements when accommodation intent is present
    extraction_res = None
    analysis_row = None
    if has_accommodation_intent:
        extraction_res = extract_requirements(
            ai_params,
            message=user_message,
            source_channel='AI_CHAT',
        )
        try:
            with db_transaction(db_params) as write_conn:
                analysis_row = RequirementAnalysisModel.create_analysis(
                    write_conn,
                    event_id=event_id,
                    attendee_id=None,
                    source_type='AI_CHAT',
                    source_reference=session_hash[:32],
                    raw_text=user_message,
                    primary_intent=primary_intent,
                    secondary_intents=secondary_intents,
                    classification_status='COMPLETED' if classification_res['valid'] else 'FAILED',
                    extracted_requirements=extraction_res['requirement_analysis']['requirements'],
                    clarification_needed=(
                        clarification_needed or extraction_res['clarification_needed']
                    ),
                    human_review_recommended=True,
                    analysis_status=extraction_res['analysis_status'],
                    error_code=None if extraction_res['valid'] else 'AI_INVALID_OUTPUT',
                )
        except pymysql.Error as exc:
            logger.warning('Could not persist AI chat analysis type=%s', type(exc).__name__)

        if (
            analysis_row
            and extraction_res.get('analysis_status') == 'COMPLETED'
            and extraction_res['requirement_analysis']['requirements']
        ):
            try:
                route_special_requests_from_analysis(
                    db_params,
                    event_id=event_id,
                    attendee_id=None,
                    requester_email=None,
                    source_channel='AI_CHAT',
                    source_reference=active_session_id[:32],
                    original_request_text=user_message,
                    analysis_id=int(analysis_row['id']),
                    validation_result=extraction_res,
                )
            except Exception as exc:
                logger.warning('Failed to route chat special request type=%s', type(exc).__name__)

    # Step 4: Route according to identified intent(s)
    if has_faq_intent:
        faq_query = classification_res.get('faq_query') or user_message
        result = _answer_from_approved_faqs(
            ai_params=ai_params,
            event=event,
            approved_faqs=approved_faqs,
            recent_turns=recent_turns,
            faq_query=faq_query,
        )
        if has_accommodation_intent:
            if result['answer_status'] == 'answered':
                result['answer'] = f"{result['answer']}\n\n{ACCOMMODATION_NOTED_NOTICE}"
            else:
                result['answer'] = ACCOMMODATION_NOTED_NOTICE
                result['requires_escalation'] = True
    elif has_accommodation_intent:
        if extraction_res and extraction_res['requirement_analysis']['ambiguity_detected'] and not extraction_res['requirement_analysis']['requirements']:
            result = {
                'answer': CLARIFICATION_MESSAGE,
                'answer_status': 'unanswered',
                'requires_escalation': True,
                'sources': [],
            }
            clarification_needed = True
        else:
            result = {
                'answer': ACCOMMODATION_NOTED_NOTICE,
                'answer_status': 'unanswered',
                'requires_escalation': True,
                'sources': [],
            }
    elif primary_intent == 'unclear':
        result = {
            'answer': CLARIFICATION_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
        }
        clarification_needed = True
    elif primary_intent == 'out_of_scope':
        result = {
            'answer': OUT_OF_SCOPE_MESSAGE,
            'answer_status': 'unanswered',
            'requires_escalation': True,
            'sources': [],
        }
    else:
        # other_event_question: check approved FAQs first; escalate cleanly if absent
        result = _answer_from_approved_faqs(
            ai_params=ai_params,
            event=event,
            approved_faqs=approved_faqs,
            recent_turns=recent_turns,
            faq_query=user_message,
        )

    trusted_ai_output = result.pop('trusted_ai_output', bool(classification_res.get('valid', True)))
    should_create_escalation = (
        bool(result.get('requires_escalation'))
        and result.get('answer_status') == 'unanswered'
        and trusted_ai_output
        and (has_faq_intent or primary_intent in {'other_event_question', 'unclear'})
    )
    if should_create_escalation:
        try:
            route_escalation_from_chat(
                db_params,
                event_id=event_id,
                attendee_id=None,
                session_id=active_session_id,
                requester_email=None,
                user_question=user_message,
                question_category=primary_intent,
                escalation_reason='Approved FAQ coverage unavailable or question requires coordinator follow-up.',
                ai_confidence=0.800 if classification_res.get('valid') else 0.450,
                trusted_ai_output=trusted_ai_output,
            )
        except Exception as exc:
            logger.warning('Failed to persist escalation record type=%s', type(exc).__name__)

    try:
        with db_transaction(db_params) as write_conn:
            AssistantTurnModel.append_turn_pair(
                write_conn,
                event_id=event_id,
                session_token_hash=session_hash,
                user_message=user_message,
                assistant_answer=result['answer'],
            )
    except pymysql.Error as exc:
        logger.warning('Failed to persist assistant conversation turn type=%s', type(exc).__name__)

    return {
        **result,
        'classification': primary_intent,
        'clarification_needed': clarification_needed,
        'session_id': active_session_id,
    }
