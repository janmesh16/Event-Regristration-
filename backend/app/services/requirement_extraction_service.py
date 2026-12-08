import re
import pymysql
from app.db import db_transaction
from app.models.attendee import AttendeeModel
from app.models.requirement_analysis import RequirementAnalysisModel
from app.prompts.requirement_extraction_prompt import (
    EXTRACTION_CATEGORIES,
    REQUIREMENT_EXTRACTION_SYSTEM_PROMPT,
    build_requirement_extraction_prompt,
)
from app.services.llm_service import generate_structured_json
from app.services.request_routing_service import route_special_requests_from_analysis
from app.utils.auth import assert_event_access
from app.utils.errors import AIServiceUnavailableError, AnalysisNotFoundError, AuthorizationError, DatabaseOperationError, RateLimitExceededError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

ALLOWED_CONFIDENCE_BANDS = {'high', 'medium', 'low'}
ACTIONABLE_CATEGORIES = set(EXTRACTION_CATEGORIES) - {'none', 'unclear'}

NO_REQUIREMENT_PHRASES = {
    'none',
    'na',
    'n/a',
    'nil',
    'no',
    'nothing',
    'no special requirements',
    'no special requirement',
    'no special accommodations',
    'no special accommodation',
    'no accommodation needed',
    'no accommodations needed',
    'no requirements',
    'no requirement',
    'not applicable',
    'i do not have any special requirements',
    'i have no special requirements',
    "i don't have any special requirements",
    'i do not have any special requirement',
    'none at this time',
}


def _normalize_ws(text: str) -> str:
    return re.sub(r'\s+', ' ', (text or '').strip()).lower()


def _is_explicit_no_requirement(message: str) -> bool:
    cleaned = re.sub(r'[.!?,;:\s]+$', '', _normalize_ws(message))
    return not cleaned or cleaned in NO_REQUIREMENT_PHRASES


def validate_extraction_output(raw_output: dict | None, original_message: str) -> dict:
    """
    Validate LLM requirement extraction JSON against schema, allowed categories,
    and verify that `evidence_text` is literally present in `original_message`.
    """
    if not isinstance(raw_output, dict):
        return {
            'valid': False,
            'requirement_analysis': {
                'requirement_detected': False,
                'requirements': [],
                'ambiguity_detected': True,
            },
            'clarification_needed': True,
            'human_review_recommended': True,
            'analysis_status': 'FAILED',
        }

    ra = raw_output.get('requirement_analysis')
    if not isinstance(ra, dict):
        return {
            'valid': False,
            'requirement_analysis': {
                'requirement_detected': False,
                'requirements': [],
                'ambiguity_detected': True,
            },
            'clarification_needed': True,
            'human_review_recommended': True,
            'analysis_status': 'FAILED',
        }

    req_detected = ra.get('requirement_detected')
    raw_items = ra.get('requirements')
    ambiguity = ra.get('ambiguity_detected')
    clarification = raw_output.get('clarification_needed', False)
    human_review = raw_output.get('human_review_recommended', False)

    if (
        not isinstance(req_detected, bool)
        or not isinstance(raw_items, list)
        or not isinstance(ambiguity, bool)
        or not isinstance(clarification, bool)
        or not isinstance(human_review, bool)
    ):
        return {
            'valid': False,
            'requirement_analysis': {
                'requirement_detected': False,
                'requirements': [],
                'ambiguity_detected': True,
            },
            'clarification_needed': True,
            'human_review_recommended': True,
            'analysis_status': 'FAILED',
        }

    normalized_msg = _normalize_ws(original_message)
    validated_items: list[dict] = []
    rejected_ungrounded = False

    for item in raw_items:
        if not isinstance(item, dict):
            continue
        category = item.get('category')
        description = item.get('description')
        evidence = item.get('evidence_text')
        conf = item.get('confidence_band')

        if (
            category not in EXTRACTION_CATEGORIES
            or not isinstance(description, str)
            or not description.strip()
            or len(description.strip()) > 500
            or not isinstance(evidence, str)
            or len(evidence.strip()) < 2
            or conf not in ALLOWED_CONFIDENCE_BANDS
        ):
            rejected_ungrounded = True
            continue

        # Evidence verification: exact quote must appear in the attendee's message
        if _normalize_ws(evidence) not in normalized_msg:
            logger.warning('Rejected extracted requirement with ungrounded evidence_text')
            rejected_ungrounded = True
            continue

        if category == 'none':
            continue

        if category == 'unclear' or conf == 'low':
            ambiguity = True
            clarification = True
            human_review = True

        validated_items.append(
            {
                'category': category,
                'description': description.strip(),
                'evidence_text': evidence.strip(),
                'confidence_band': conf,
            }
        )

    final_detected = len(validated_items) > 0 and any(
        item['category'] in ACTIONABLE_CATEGORIES for item in validated_items
    )

    # If model claimed requirements existed, but all items failed evidence verification
    if req_detected and not validated_items and rejected_ungrounded:
        ambiguity = True
        clarification = True
        human_review = True

    if final_detected:
        human_review = True

    return {
        'valid': True,
        'requirement_analysis': {
            'requirement_detected': final_detected,
            'requirements': validated_items,
            'ambiguity_detected': ambiguity,
        },
        'clarification_needed': clarification,
        'human_review_recommended': human_review,
        'analysis_status': 'COMPLETED',
    }


def extract_requirements(
    ai_params: dict,
    *,
    message: str,
    source_channel: str = 'AI_CHAT',
) -> dict:
    """
    Analyze natural-language attendee text to extract explicitly stated requirements.
    Returns backend-validated structured extraction result without mutating DB state.
    """
    if _is_explicit_no_requirement(message):
        return {
            'valid': True,
            'requirement_analysis': {
                'requirement_detected': False,
                'requirements': [],
                'ambiguity_detected': False,
            },
            'clarification_needed': False,
            'human_review_recommended': False,
            'analysis_status': 'COMPLETED',
        }

    prompt = build_requirement_extraction_prompt(
        message=message,
        source_channel=source_channel,
    )
    raw_ai = generate_structured_json(
        ai_params,
        system_prompt=REQUIREMENT_EXTRACTION_SYSTEM_PROMPT,
        user_prompt=prompt,
    )
    return validate_extraction_output(raw_ai, message)


def analyze_registration_notes_post_commit(
    db_params: dict,
    ai_params: dict,
    *,
    event_id: int,
    registration_code: str,
    notes_submitted: str | None,
    attendee_id: int | None = None,
) -> dict | None:
    """
    Run requirement extraction ONLY AFTER the registration transaction has committed.
    If AI fails or is unconfigured, persists `FAILED` analysis status for safe retry
    and NEVER rolls back or invalidates the confirmed registration.
    """
    if not notes_submitted or not notes_submitted.strip():
        return None

    cleaned_notes = notes_submitted.strip()
    primary_intent = 'special_accommodation_request'
    extracted_items: list[dict] = []
    clarification_needed = False
    human_review_recommended = True
    analysis_status = 'PENDING'
    error_code: str | None = None

    result: dict | None = None
    try:
        result = extract_requirements(
            ai_params,
            message=cleaned_notes,
            source_channel='REGISTRATION_FORM',
        )
        analysis_status = result['analysis_status']
        ra = result['requirement_analysis']
        extracted_items = ra['requirements']
        clarification_needed = result['clarification_needed']
        human_review_recommended = result['human_review_recommended']
        if analysis_status == 'FAILED':
            error_code = 'AI_INVALID_OUTPUT'
        elif not ra['requirement_detected'] and not ra['ambiguity_detected']:
            primary_intent = 'none'
        elif ra['ambiguity_detected'] and not extracted_items:
            primary_intent = 'unclear'
    except (AIServiceUnavailableError, RateLimitExceededError) as exc:
        analysis_status = 'FAILED'
        error_code = getattr(exc, 'code', 'AI_SERVICE_UNAVAILABLE')
        logger.warning(
            'Post-registration requirement analysis deferred/failed event_id=%s reg_code=%s code=%s',
            event_id,
            registration_code,
            error_code,
        )
    except Exception as exc:
        analysis_status = 'FAILED'
        error_code = 'ANALYSIS_ERROR'
        logger.warning(
            'Unexpected post-registration analysis failure reg_code=%s type=%s',
            registration_code,
            type(exc).__name__,
        )

    analysis_row = None
    requester_email = None
    try:
        with db_transaction(db_params) as conn:
            resolved_attendee_id = (
                attendee_id
                if attendee_id is not None
                else AttendeeModel.get_id_by_registration_code(conn, registration_code)
            )
            if resolved_attendee_id is not None:
                with conn.cursor() as cur:
                    cur.execute("SELECT email FROM attendees WHERE id = %s LIMIT 1", (resolved_attendee_id,))
                    att_row = cur.fetchone()
                    if att_row:
                        requester_email = att_row.get('email')

            analysis_row = RequirementAnalysisModel.create_analysis(
                conn,
                event_id=event_id,
                attendee_id=resolved_attendee_id,
                source_type='REGISTRATION_FORM',
                source_reference=registration_code,
                raw_text=cleaned_notes,
                primary_intent=primary_intent,
                secondary_intents=[],
                classification_status=analysis_status,
                extracted_requirements=extracted_items,
                clarification_needed=clarification_needed,
                human_review_recommended=human_review_recommended,
                analysis_status=analysis_status,
                error_code=error_code,
            )
    except pymysql.Error as exc:
        logger.warning(
            'Could not store requirement_analysis record reg_code=%s type=%s',
            registration_code,
            type(exc).__name__,
        )
        return None

    if analysis_row and analysis_status == 'COMPLETED' and result and extracted_items:
        try:
            route_special_requests_from_analysis(
                db_params,
                event_id=event_id,
                attendee_id=analysis_row.get('attendee_id'),
                requester_email=requester_email,
                source_channel='REGISTRATION_FORM',
                source_reference=registration_code,
                original_request_text=cleaned_notes,
                analysis_id=int(analysis_row['id']),
                validation_result=result,
            )
        except Exception as exc:
            logger.warning(
                'Post-analysis request routing failed reg_code=%s type=%s',
                registration_code,
                type(exc).__name__,
            )

    return analysis_row


def retry_failed_analysis(
    db_params: dict,
    ai_params: dict,
    *,
    admin: dict,
    analysis_id: int,
) -> dict:
    """Safely re-run extraction for a failed/pending analysis and idempotently route requirements."""
    from app.db import get_db_connection

    conn = None
    try:
        conn = get_db_connection(db_params)
        existing = RequirementAnalysisModel.get_by_id(conn, analysis_id)
        if not existing:
            raise AnalysisNotFoundError()
        assert_event_access(admin, int(existing['event_id']))
        requester_email = None
        if existing.get('attendee_id') is not None:
            with conn.cursor() as cur:
                cur.execute("SELECT email FROM attendees WHERE id = %s LIMIT 1", (existing['attendee_id'],))
                att = cur.fetchone()
                if att:
                    requester_email = att.get('email')
    except (AnalysisNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    cleaned_notes = (existing.get('raw_text') or '').strip()
    result = extract_requirements(
        ai_params,
        message=cleaned_notes,
        source_channel=existing['source_type'],
    )
    analysis_status = result['analysis_status']
    ra = result['requirement_analysis']
    extracted_items = ra['requirements']
    primary_intent = existing['primary_intent']
    if analysis_status == 'COMPLETED':
        if not ra['requirement_detected'] and not ra['ambiguity_detected']:
            primary_intent = 'none'
        elif extracted_items:
            primary_intent = 'special_accommodation_request'
        elif ra['ambiguity_detected']:
            primary_intent = 'unclear'

    with db_transaction(db_params) as write_conn:
        updated = RequirementAnalysisModel.update_analysis(
            write_conn,
            analysis_id,
            primary_intent=primary_intent,
            classification_status=analysis_status,
            extracted_requirements=extracted_items,
            clarification_needed=result['clarification_needed'],
            human_review_recommended=result['human_review_recommended'],
            analysis_status=analysis_status,
            error_code='AI_INVALID_OUTPUT' if analysis_status == 'FAILED' else None,
        )

    routed_requests: list[dict] = []
    if analysis_status == 'COMPLETED' and extracted_items:
        routed_requests = route_special_requests_from_analysis(
            db_params,
            event_id=int(existing['event_id']),
            attendee_id=existing.get('attendee_id'),
            requester_email=requester_email,
            source_channel=existing['source_type'],
            source_reference=existing.get('source_reference'),
            original_request_text=cleaned_notes,
            analysis_id=analysis_id,
            validation_result=result,
        )

    return {
        'analysis_id': analysis_id,
        'analysis_status': updated['analysis_status'],
        'extracted_requirements': extracted_items,
        'routed_requests': routed_requests,
    }
