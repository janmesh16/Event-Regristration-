from flask import Blueprint, current_app, jsonify, request
from app.schemas.assistant_schema import validate_assistant_message_payload
from app.services.faq_assistant_service import answer_event_question
from app.utils.errors import RateLimitExceededError, ValidationError
from app.utils.rate_limiter import assistant_rate_limiter

assistant_bp = Blueprint('assistant', __name__, url_prefix='/api/assistant')


@assistant_bp.post('/message')
def assistant_message():
    limit = int(current_app.config.get('ASSISTANT_RATE_LIMIT_PER_MINUTE', 30))
    client_key = f"{request.remote_addr or 'unknown'}:assistant_message"
    if not assistant_rate_limiter.allow(client_key, limit=limit, window_seconds=60):
        raise RateLimitExceededError(
            'Too many assistant questions sent. Please wait a minute before trying again.'
        )

    if not request.is_json:
        raise ValidationError(
            message='Request Content-Type must be application/json.',
            code='INVALID_JSON',
        )

    raw_payload = request.get_json(silent=True)
    if raw_payload is None:
        raise ValidationError(
            message='Malformed JSON request body.',
            code='INVALID_JSON',
        )

    validated = validate_assistant_message_payload(raw_payload)
    result = answer_event_question(
        current_app.config['DB_PARAMS'],
        current_app.config['AI_PARAMS'],
        event_id=validated['event_id'],
        user_message=validated['message'],
        session_id=validated['session_id'],
    )

    return jsonify({'success': True, 'data': result}), 200
