from flask import Blueprint, current_app, g, jsonify, make_response, request
from app.db import get_db_connection
from app.models.requirement_analysis import RequirementAnalysisModel
from app.schemas.admin_schema import (
    validate_admin_login_payload,
    validate_attendee_list_params,
    validate_requests_list_params,
)
from app.schemas.assistant_schema import (
    validate_faq_create_payload,
    validate_faq_update_payload,
)
from app.schemas.notification_schema import validate_notifications_list_params
from app.schemas.request_routing_schema import (
    ALLOWED_ESCALATION_STATUSES,
    ALLOWED_SPECIAL_REQUEST_STATUSES,
    validate_assignment_payload,
    validate_escalations_list_params,
    validate_internal_note_payload,
    validate_special_requests_list_params,
    validate_status_update_payload,
)
from app.services.admin_auth_service import authenticate_admin, logout_admin_session
from app.services.admin_service import (
    get_attendee_details,
    get_attendees_list,
    get_dashboard_summary,
)
from app.services.faq_admin_service import (
    create_admin_faq,
    list_admin_faqs,
    update_admin_faq,
)
from app.services.notification_service import (
    get_admin_notification_detail,
    get_admin_notification_summary,
    list_admin_notifications,
    process_due_notifications,
    retry_admin_notification,
)
from app.services.request_routing_service import (
    add_escalation_note,
    add_special_request_note,
    assign_escalation,
    assign_special_request,
    get_escalation_detail,
    get_escalation_history,
    get_special_request_detail,
    get_special_request_history,
    list_assignable_staff,
    list_escalations,
    list_special_requests,
    list_staff_alerts,
    mark_staff_alert_read,
    update_escalation_status,
    update_special_request_status,
)
from app.services.requirement_extraction_service import retry_failed_analysis
from app.utils.auth import ALL_ADMIN_ROLES, require_admin
from app.utils.errors import (
    AnalysisNotFoundError,
    AttendeeNotFoundError,
    EscalationNotFoundError,
    FaqNotFoundError,
    NotificationNotFoundError,
    RateLimitExceededError,
    RequestNotFoundError,
    ValidationError,
)
from app.utils.rate_limiter import notification_retry_rate_limiter

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')


@admin_bp.post('/auth/login')
def admin_login():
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

    creds = validate_admin_login_payload(raw_payload)
    ttl_minutes = int(current_app.config.get('ADMIN_SESSION_TTL_MINUTES', 480))
    auth_result = authenticate_admin(
        current_app.config['DB_PARAMS'],
        email=creds['email'],
        password=creds['password'],
        session_ttl_minutes=ttl_minutes,
    )

    response = make_response(
        jsonify(
            {
                'success': True,
                'data': {
                    'admin': auth_result['admin'],
                    'csrf_token': auth_result['csrf_token'],
                    'expires_at': auth_result['expires_at'],
                },
            }
        ),
        200,
    )

    response.set_cookie(
        current_app.config.get('ADMIN_SESSION_COOKIE_NAME', 'eventflow_admin_session'),
        auth_result['raw_session_token'],
        max_age=ttl_minutes * 60,
        httponly=True,
        secure=bool(current_app.config.get('COOKIE_SECURE', False)),
        samesite=current_app.config.get('COOKIE_SAMESITE', 'Lax'),
        path='/',
    )
    return response


@admin_bp.post('/auth/logout')
@require_admin(allowed_roles=ALL_ADMIN_ROLES, check_csrf=True)
def admin_logout():
    logout_admin_session(
        current_app.config['DB_PARAMS'],
        g.admin_session['session_id'],
    )
    response = make_response(
        jsonify({'success': True, 'message': 'Logged out successfully.'}),
        200,
    )
    response.delete_cookie(
        current_app.config.get('ADMIN_SESSION_COOKIE_NAME', 'eventflow_admin_session'),
        path='/',
        samesite=current_app.config.get('COOKIE_SAMESITE', 'Lax'),
    )
    return response


@admin_bp.get('/auth/me')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_me():
    return (
        jsonify(
            {
                'success': True,
                'data': {
                    'admin': g.current_admin,
                    'csrf_token': g.admin_session['csrf_token'],
                },
            }
        ),
        200,
    )


@admin_bp.get('/dashboard/summary')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_dashboard_summary():
    data = get_dashboard_summary(
        current_app.config['DB_PARAMS'],
        scoped_event_id=g.current_admin.get('assigned_event_id'),
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/attendees')
@require_admin()
def admin_list_attendees():
    filters = validate_attendee_list_params(request.args)
    data = get_attendees_list(current_app.config['DB_PARAMS'], filters)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/attendees/<int:attendee_id>')
@require_admin()
def admin_attendee_detail(attendee_id: int):
    if attendee_id <= 0:
        raise AttendeeNotFoundError()
    data = get_attendee_details(current_app.config['DB_PARAMS'], attendee_id)
    return jsonify({'success': True, 'data': data}), 200


def _require_json_dict() -> dict:
    if not request.is_json:
        raise ValidationError(
            message='Request Content-Type must be application/json.',
            code='INVALID_JSON',
        )
    raw_payload = request.get_json(silent=True)
    if raw_payload is None:
        raise ValidationError(message='Malformed JSON request body.', code='INVALID_JSON')
    return raw_payload


@admin_bp.get('/requests')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_list_requests():
    filters = validate_special_requests_list_params(request.args)
    data = list_special_requests(current_app.config['DB_PARAMS'], g.current_admin, filters)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/requests/<int:request_id>')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_get_request_detail(request_id: int):
    if request_id <= 0:
        raise RequestNotFoundError()
    data = get_special_request_detail(current_app.config['DB_PARAMS'], g.current_admin, request_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.patch('/requests/<int:request_id>/assign')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_assign_request(request_id: int):
    if request_id <= 0:
        raise RequestNotFoundError()
    payload = validate_assignment_payload(_require_json_dict())
    data = assign_special_request(
        current_app.config['DB_PARAMS'], g.current_admin, request_id, payload['staff_id']
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.patch('/requests/<int:request_id>/status')
@require_admin(allowed_roles=ALL_ADMIN_ROLES, check_csrf=True)
def admin_update_request_status(request_id: int):
    if request_id <= 0:
        raise RequestNotFoundError()
    payload = validate_status_update_payload(
        _require_json_dict(), allowed_statuses=ALLOWED_SPECIAL_REQUEST_STATUSES
    )
    data = update_special_request_status(
        current_app.config['DB_PARAMS'],
        g.current_admin,
        request_id,
        new_status=payload['status'],
        notes=payload['notes'],
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/requests/<int:request_id>/notes')
@require_admin(allowed_roles=ALL_ADMIN_ROLES, check_csrf=True)
def admin_add_request_note(request_id: int):
    if request_id <= 0:
        raise RequestNotFoundError()
    payload = validate_internal_note_payload(_require_json_dict())
    data = add_special_request_note(
        current_app.config['DB_PARAMS'], g.current_admin, request_id, payload['note_text']
    )
    return jsonify({'success': True, 'data': data}), 201


@admin_bp.get('/requests/<int:request_id>/history')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_get_request_history(request_id: int):
    if request_id <= 0:
        raise RequestNotFoundError()
    data = get_special_request_history(current_app.config['DB_PARAMS'], g.current_admin, request_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/escalations')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'))
def admin_list_escalations():
    filters = validate_escalations_list_params(request.args)
    data = list_escalations(current_app.config['DB_PARAMS'], g.current_admin, filters)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/escalations/<int:escalation_id>')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'))
def admin_get_escalation_detail(escalation_id: int):
    if escalation_id <= 0:
        raise EscalationNotFoundError()
    data = get_escalation_detail(current_app.config['DB_PARAMS'], g.current_admin, escalation_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.patch('/escalations/<int:escalation_id>/assign')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_assign_escalation(escalation_id: int):
    if escalation_id <= 0:
        raise EscalationNotFoundError()
    payload = validate_assignment_payload(_require_json_dict())
    data = assign_escalation(
        current_app.config['DB_PARAMS'], g.current_admin, escalation_id, payload['staff_id']
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.patch('/escalations/<int:escalation_id>/status')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_update_escalation_status(escalation_id: int):
    if escalation_id <= 0:
        raise EscalationNotFoundError()
    payload = validate_status_update_payload(
        _require_json_dict(), allowed_statuses=ALLOWED_ESCALATION_STATUSES
    )
    data = update_escalation_status(
        current_app.config['DB_PARAMS'],
        g.current_admin,
        escalation_id,
        new_status=payload['status'],
        notes=payload['notes'],
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/escalations/<int:escalation_id>/notes')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_add_escalation_note(escalation_id: int):
    if escalation_id <= 0:
        raise EscalationNotFoundError()
    payload = validate_internal_note_payload(_require_json_dict())
    data = add_escalation_note(
        current_app.config['DB_PARAMS'], g.current_admin, escalation_id, payload['note_text']
    )
    return jsonify({'success': True, 'data': data}), 201


@admin_bp.get('/escalations/<int:escalation_id>/history')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'))
def admin_get_escalation_history(escalation_id: int):
    if escalation_id <= 0:
        raise EscalationNotFoundError()
    data = get_escalation_history(current_app.config['DB_PARAMS'], g.current_admin, escalation_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/staff')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_list_staff():
    raw_event_id = request.args.get('event_id')
    event_id = int(raw_event_id) if raw_event_id and raw_event_id.isdigit() else None
    staff = list_assignable_staff(current_app.config['DB_PARAMS'], g.current_admin, event_id=event_id)
    return jsonify({'success': True, 'data': {'staff': staff}}), 200


@admin_bp.get('/alerts')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_list_alerts():
    raw_event_id = request.args.get('event_id')
    event_id = int(raw_event_id) if raw_event_id and raw_event_id.isdigit() else None
    raw_read = request.args.get('is_read')
    is_read = None
    if raw_read is not None and raw_read != '':
        is_read = raw_read.strip().lower() in ('1', 'true', 'yes')
    data = list_staff_alerts(
        current_app.config['DB_PARAMS'], g.current_admin, event_id=event_id, is_read=is_read
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.patch('/alerts/<int:alert_id>/read')
@require_admin(allowed_roles=ALL_ADMIN_ROLES, check_csrf=True)
def admin_mark_alert_read(alert_id: int):
    if alert_id <= 0:
        raise RequestNotFoundError('The requested internal alert was not found.')
    data = mark_staff_alert_read(current_app.config['DB_PARAMS'], g.current_admin, alert_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/analyses/<int:analysis_id>/retry')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_retry_analysis(analysis_id: int):
    if analysis_id <= 0:
        raise AnalysisNotFoundError()
    data = retry_failed_analysis(
        current_app.config['DB_PARAMS'],
        current_app.config['AI_PARAMS'],
        admin=g.current_admin,
        analysis_id=analysis_id,
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/faqs')
@require_admin()
def admin_get_faqs():
    raw_event_id = request.args.get('event_id')
    event_id = None
    if raw_event_id is not None and raw_event_id != '':
        if not raw_event_id.isdigit() or int(raw_event_id) <= 0:
            raise ValidationError(
                message='Invalid event_id query parameter.',
                details=[{'field': 'event_id', 'issue': 'Must be a positive integer.'}],
                fields={'event_id': 'Must be a positive integer.'},
            )
        event_id = int(raw_event_id)

    data = list_admin_faqs(current_app.config['DB_PARAMS'], event_id=event_id)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/faqs')
@require_admin(check_csrf=True)
def admin_create_faq():
    if not request.is_json:
        raise ValidationError(
            message='Request Content-Type must be application/json.',
            code='INVALID_JSON',
        )
    raw_payload = request.get_json(silent=True)
    if raw_payload is None:
        raise ValidationError(message='Malformed JSON request body.', code='INVALID_JSON')

    validated = validate_faq_create_payload(raw_payload)
    created = create_admin_faq(
        current_app.config['DB_PARAMS'], validated, g.current_admin['id']
    )
    return jsonify({'success': True, 'data': created}), 201


@admin_bp.patch('/faqs/<int:faq_id>')
@require_admin(check_csrf=True)
def admin_update_faq(faq_id: int):
    if faq_id <= 0:
        raise FaqNotFoundError()
    if not request.is_json:
        raise ValidationError(
            message='Request Content-Type must be application/json.',
            code='INVALID_JSON',
        )
    raw_payload = request.get_json(silent=True)
    if raw_payload is None:
        raise ValidationError(message='Malformed JSON request body.', code='INVALID_JSON')

    updates = validate_faq_update_payload(raw_payload)
    updated = update_admin_faq(
        current_app.config['DB_PARAMS'], faq_id, updates, g.current_admin['id']
    )
    return jsonify({'success': True, 'data': updated}), 200


@admin_bp.get('/analyses')
@require_admin()
def admin_list_analyses():
    """Protected endpoint exposing internal requirement extraction & classification analyses."""
    raw_event_id = request.args.get('event_id')
    event_id = int(raw_event_id) if raw_event_id and raw_event_id.isdigit() else None
    raw_status = request.args.get('analysis_status')
    analysis_status = (
        raw_status.strip().upper()
        if raw_status and raw_status.strip().upper() in {'PENDING', 'COMPLETED', 'FAILED'}
        else None
    )

    conn = get_db_connection(current_app.config['DB_PARAMS'])
    try:
        items = RequirementAnalysisModel.list_analyses(
            conn, event_id=event_id, analysis_status=analysis_status
        )
    finally:
        conn.close()

    return jsonify({'success': True, 'data': {'items': items}}), 200


@admin_bp.get('/notifications')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_list_notifications():
    filters = validate_notifications_list_params(request.args)
    data = list_admin_notifications(current_app.config['DB_PARAMS'], g.current_admin, filters)
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.get('/notifications/summary')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_notifications_summary():
    summary = get_admin_notification_summary(current_app.config['DB_PARAMS'], g.current_admin)
    return jsonify({'success': True, 'data': {'summary': summary}}), 200


@admin_bp.get('/notifications/<int:notification_id>')
@require_admin(allowed_roles=ALL_ADMIN_ROLES)
def admin_notification_detail(notification_id: int):
    if notification_id <= 0:
        raise NotificationNotFoundError()
    data = get_admin_notification_detail(
        current_app.config['DB_PARAMS'], g.current_admin, notification_id
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/notifications/<int:notification_id>/retry')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_retry_notification(notification_id: int):
    if notification_id <= 0:
        raise NotificationNotFoundError()
    limit = int(current_app.config.get('MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE', 15))
    rate_key = f"admin_retry:{g.current_admin['id']}"
    if not notification_retry_rate_limiter.allow(rate_key, limit=limit, window_seconds=60):
        raise RateLimitExceededError(
            'Too many manual notification retry attempts. Please wait a moment.'
        )

    data = retry_admin_notification(
        current_app.config['DB_PARAMS'],
        current_app.config.get('MAIL_PARAMS', {}),
        g.current_admin,
        notification_id,
    )
    return jsonify({'success': True, 'data': data}), 200


@admin_bp.post('/notifications/process-due')
@require_admin(allowed_roles=('COORDINATOR', 'SUPER_ADMIN'), check_csrf=True)
def admin_process_due_notifications():
    limit = int(current_app.config.get('MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE', 15))
    rate_key = f"admin_process_due:{g.current_admin['id']}"
    if not notification_retry_rate_limiter.allow(rate_key, limit=limit, window_seconds=60):
        raise RateLimitExceededError(
            'Too many notification processing requests. Please wait a moment.'
        )
    processed = process_due_notifications(
        current_app.config['DB_PARAMS'],
        current_app.config.get('MAIL_PARAMS', {}),
    )
    return jsonify({'success': True, 'data': {'processed': processed, 'count': len(processed)}}), 200
