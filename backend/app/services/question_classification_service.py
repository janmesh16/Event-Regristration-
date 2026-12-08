from app.prompts.question_classification_prompt import (
    CLASSIFICATION_CATEGORIES,
    QUESTION_CLASSIFICATION_SYSTEM_PROMPT,
    build_question_classification_prompt,
)
from app.services.llm_service import generate_structured_json
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

ALLOWED_CONFIDENCE_BANDS = {'high', 'medium', 'low'}


def validate_classification_output(raw_output: dict | None) -> dict:
    """
    Validate LLM classification JSON against allowed categories, confidence bands,
    multi-intent structure, and safe review flags.
    """
    fallback = {
        'valid': False,
        'primary_intent': 'unclear',
        'secondary_intents': [],
        'classification': {
            'category': 'unclear',
            'confidence_band': 'low',
        },
        'faq_query': None,
        'clarification_needed': True,
        'human_review_recommended': True,
    }

    if not isinstance(raw_output, dict):
        return fallback

    primary_intent = raw_output.get('primary_intent')
    secondary_raw = raw_output.get('secondary_intents', [])
    classification = raw_output.get('classification')
    faq_query = raw_output.get('faq_query')
    clarification = raw_output.get('clarification_needed')
    human_review = raw_output.get('human_review_recommended')

    if (
        primary_intent not in CLASSIFICATION_CATEGORIES
        or not isinstance(secondary_raw, list)
        or not isinstance(classification, dict)
        or not isinstance(clarification, bool)
        or not isinstance(human_review, bool)
    ):
        logger.warning('Invalid question classification structure returned by LLM')
        return fallback

    conf_band = classification.get('confidence_band')
    cat_label = classification.get('category')
    if conf_band not in ALLOWED_CONFIDENCE_BANDS or cat_label not in CLASSIFICATION_CATEGORIES:
        return fallback

    # Validate secondary intents (deduplicated, valid enum, excluding primary)
    secondary_intents: list[str] = []
    for item in secondary_raw:
        if (
            isinstance(item, str)
            and item in CLASSIFICATION_CATEGORIES
            and item != primary_intent
            and item not in secondary_intents
        ):
            secondary_intents.append(item)
        elif item not in CLASSIFICATION_CATEGORIES:
            logger.warning('Rejected invalid secondary classification category')
            return fallback

    cleaned_faq_query: str | None = None
    if faq_query is not None:
        if isinstance(faq_query, str) and faq_query.strip():
            cleaned_faq_query = faq_query.strip()[:500]
        elif not isinstance(faq_query, str):
            return fallback

    # Enforce review/clarification rules on low confidence or unclear intent
    if primary_intent == 'unclear' or conf_band == 'low':
        clarification = True
        human_review = True
    if primary_intent == 'special_accommodation_request' or 'special_accommodation_request' in secondary_intents:
        human_review = True

    return {
        'valid': True,
        'primary_intent': primary_intent,
        'secondary_intents': secondary_intents,
        'classification': {
            'category': primary_intent,
            'confidence_band': conf_band,
        },
        'faq_query': cleaned_faq_query,
        'clarification_needed': clarification,
        'human_review_recommended': human_review,
    }


def classify_question(
    ai_params: dict,
    *,
    message: str,
    conversation_history: list[dict] | None = None,
) -> dict:
    """Classify an attendee message into primary and secondary intents using the configured LLM."""
    prompt = build_question_classification_prompt(
        message=message,
        conversation_history=conversation_history,
    )
    raw_ai = generate_structured_json(
        ai_params,
        system_prompt=QUESTION_CLASSIFICATION_SYSTEM_PROMPT,
        user_prompt=prompt,
    )
    return validate_classification_output(raw_ai)
