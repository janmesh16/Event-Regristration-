from flask import Blueprint, current_app, jsonify, request
from app.schemas.registration_schema import validate_registration_payload
from app.services.notification_service import notify_registration_confirmed
from app.services.registration_service import (
    check_database_health,
    get_public_event_info,
    register_attendee,
)
from app.services.requirement_extraction_service import analyze_registration_notes_post_commit
from app.utils.errors import ValidationError

registration_bp = Blueprint('registration', __name__, url_prefix='/api')


@registration_bp.get('/health')
def health_check():
    db_params = current_app.config['DB_PARAMS']
    db_ok = check_database_health(db_params)
    status_code = 200 if db_ok else 503
    return (
        jsonify(
            {
                'status': 'ok' if db_ok else 'degraded',
                'db': 'connected' if db_ok else 'unavailable',
            }
        ),
        status_code,
    )


@registration_bp.get('/event-info')
def event_info():
    raw_event_id = request.args.get('event_id')
    event_id = None
    if raw_event_id is not None:
        if not raw_event_id.isdigit() or int(raw_event_id) <= 0:
            raise ValidationError(
                message='Invalid event_id query parameter.',
                code='INVALID_QUERY_PARAM',
                details=[{'field': 'event_id', 'issue': 'Must be a positive integer.'}],
                fields={'event_id': 'Must be a positive integer.'},
            )
        event_id = int(raw_event_id)

    data = get_public_event_info(current_app.config['DB_PARAMS'], event_id=event_id)
    return jsonify({'success': True, 'data': data}), 200


@registration_bp.post('/registrations')
def create_registration():
    if not request.is_json:
        raise ValidationError(
            message='Request Content-Type must be application/json with a valid JSON body.',
            code='INVALID_JSON',
        )

    raw_payload = request.get_json(silent=True)
    if raw_payload is None:
        raise ValidationError(
            message='Malformed JSON request body.',
            code='INVALID_JSON',
        )

    validated = validate_registration_payload(raw_payload)
    result = register_attendee(current_app.config['DB_PARAMS'], validated)

    # Phase 8: Enqueue & dispatch registration acknowledgement ONLY AFTER transaction commits
    mail_params = current_app.config.get('MAIL_PARAMS', {})
    provider_mode = (mail_params.get('provider') or 'disabled').strip().lower()
    try:
        notif = notify_registration_confirmed(
            current_app.config['DB_PARAMS'],
            mail_params,
            event_id=validated['event_id'],
            attendee_id=None,
            registration_code=result['registration_code'],
            full_name=result['full_name'],
            email=result['email'],
            ticket_type=validated['ticket_type'],
        )
        if notif and provider_mode != 'disabled':
            d_status = notif.get('delivery_status')
            if d_status == 'sent':
                result['acknowledgement_status'] = 'EMAIL_SENT'
            elif d_status in ('pending', 'processing'):
                result['acknowledgement_status'] = 'EMAIL_QUEUED'
            elif d_status in ('failed', 'retry_scheduled'):
                result['acknowledgement_status'] = 'EMAIL_FAILED'
    except Exception:
        pass

    # Phase 6: Analyze special requirements ONLY AFTER registration transaction commits
    if validated.get('notes_submitted'):
        analyze_registration_notes_post_commit(
            current_app.config['DB_PARAMS'],
            current_app.config['AI_PARAMS'],
            event_id=validated['event_id'],
            registration_code=result['registration_code'],
            notes_submitted=validated['notes_submitted'],
        )

    return (
        jsonify(
            {
                'success': True,
                'message': 'Registration completed successfully.',
                'data': result,
            }
        ),
        201,
    )
