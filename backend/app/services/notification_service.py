from datetime import date, datetime, timezone
import hashlib
import json
import math
import threading
import pymysql
from app.db import db_transaction, get_db_connection
from app.models.admin_user import AdminUserModel
from app.models.attendee import AttendeeModel
from app.models.event import EventModel
from app.models.notification_outbox import NotificationOutboxModel
from app.services.email_service import EmailDeliveryError, send_email_via_provider
from app.services.email_template_service import render_email_template
from app.utils.auth import assert_event_access
from app.utils.errors import (
    AuthorizationError,
    DatabaseOperationError,
    NotificationNotFoundError,
    NotificationRetryNotAllowedError,
)
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

REQUEST_STATUS_ATTENDEE_LABELS = {
    'UNASSIGNED': ('Request received', 'Your request has been logged and is awaiting review by our event team.'),
    'PENDING': ('Request received', 'Your request has been logged and is awaiting review by our event team.'),
    'PENDING_REVIEW': ('Request received', 'Your request has been logged and is awaiting review by our event team.'),
    'IN_REVIEW': ('Request under review', 'Our event organizing team is currently reviewing your request.'),
    'ASSIGNED': ('Request under review', 'An event team member has been assigned to review your request.'),
    'IN_PROGRESS': ('Request under review', 'Our team is actively working on coordinating your request.'),
    'AWAITING_ATTENDEE': ('Additional information required', 'Our organizing team needs additional clarification regarding your request. Please reply or check with our desk.'),
    'RESOLVED': ('Request resolved', 'Your special request has been reviewed and marked as resolved by our event team.'),
    'FULFILLED': ('Request resolved', 'Your special request arrangements have been completed by our event team.'),
    'APPROVED': ('Request approved', 'An authorized event coordinator has confirmed accommodation arrangements for your request.'),
    'REJECTED': ('Request update', 'Our event organizing team was unable to accommodate this request as submitted. Please contact the coordinator desk if you have questions.'),
}


def _iso_str(val) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.strftime('%Y-%m-%dT%H:%M:%S')
        return val.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if isinstance(val, date):
        return val.isoformat()
    return str(val)


def mask_email(email: str | None) -> str:
    """Mask email local-part for safe administrative UI display."""
    if not email or '@' not in email:
        return '***'
    local, domain = email.split('@', 1)
    if len(local) <= 2:
        masked_local = local[0] + '*' if local else '*'
    else:
        masked_local = local[:2] + '***'
    return f'{masked_local}@{domain}'


def _build_idempotency_key(*parts: object) -> str:
    return hashlib.sha256('|'.join(str(p or '') for p in parts).encode('utf-8')).hexdigest()[:64]


def _format_event_schedule(event: dict) -> tuple[str, str]:
    start_dt = event.get('start_time')
    end_dt = event.get('end_time')
    tz = event.get('timezone') or 'UTC'
    if isinstance(start_dt, str):
        return start_dt, tz
    if not isinstance(start_dt, datetime):
        return 'Date to be confirmed by organizer', 'Timing to be confirmed by organizer'

    date_str = start_dt.strftime('%B %d, %Y')
    if isinstance(end_dt, datetime):
        if start_dt.date() == end_dt.date():
            time_str = f"{start_dt.strftime('%I:%M %p').lstrip('0')} – {end_dt.strftime('%I:%M %p').lstrip('0')} ({tz})"
        else:
            date_str = f"{start_dt.strftime('%B %d, %Y')} – {end_dt.strftime('%B %d, %Y')}"
            time_str = f"{start_dt.strftime('%I:%M %p').lstrip('0')} – {end_dt.strftime('%I:%M %p').lstrip('0')} ({tz})"
    else:
        time_str = f"{start_dt.strftime('%I:%M %p').lstrip('0')} ({tz})"
    return date_str, time_str


def _format_notification_row(row: dict) -> dict:
    reference_target = (
        row.get('registration_code')
        or row.get('request_reference')
        or row.get('escalation_reference')
        or None
    )
    return {
        'id': int(row['id']),
        'notification_reference': row.get('notification_reference') or f"NTF-{int(row['id']):05d}",
        'notification_type': row['notification_type'],
        'channel': row['channel'],
        'event_id': int(row['event_id']),
        'event_title': row.get('event_title'),
        'event_code': row.get('event_code'),
        'attendee_id': int(row['attendee_id']) if row.get('attendee_id') is not None else None,
        'request_id': int(row['request_id']) if row.get('request_id') is not None else None,
        'escalation_id': int(row['escalation_id']) if row.get('escalation_id') is not None else None,
        'related_reference': reference_target,
        'recipient_masked': mask_email(row.get('recipient_email')),
        'subject': row['subject'],
        'template_name': row.get('template_name'),
        'delivery_status': row['delivery_status'],
        'provider_name': row.get('provider_name'),
        'provider_message_id': row.get('provider_message_id'),
        'retry_count': int(row.get('retry_count') or 0),
        'max_retries': int(row.get('max_retries') or 3),
        'next_retry_at': _iso_str(row.get('next_retry_at')),
        'last_error_code': row.get('last_error_code'),
        'error_message': row.get('error_message'),
        'sent_at': _iso_str(row.get('sent_at')),
        'last_attempt_at': _iso_str(row.get('last_attempt_at')),
        'created_at': _iso_str(row.get('created_at')),
        'updated_at': _iso_str(row.get('updated_at')),
    }


def _format_attempt(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'attempt_number': int(row['attempt_number']),
        'provider_name': row['provider_name'],
        'attempt_status': row['attempt_status'],
        'provider_message_id': row.get('provider_message_id'),
        'error_code': row.get('error_code'),
        'error_message': row.get('error_message'),
        'attempted_at': _iso_str(row.get('attempted_at')),
    }


def dispatch_notification_by_id(
    db_params: dict,
    mail_params: dict,
    notification_id: int,
    *,
    allow_manual_retry: bool = False,
) -> dict | None:
    """
    Atomically claim a queued notification, render its safe templates, invoke the configured
    email provider outside the DB lock, and persist delivery status & retry classification.
    """
    with db_transaction(db_params) as conn:
        claimed_row, claimed = NotificationOutboxModel.claim_for_processing(
            conn, notification_id, allow_manual_retry=allow_manual_retry
        )
        if not claimed or not claimed_row:
            if not claimed_row:
                return None
            return claimed_row

    payload_raw = claimed_row.get('payload_summary')
    if isinstance(payload_raw, str):
        try:
            context = json.loads(payload_raw)
        except Exception:
            context = {}
    elif isinstance(payload_raw, dict):
        context = payload_raw
    else:
        context = {}

    context['subject'] = claimed_row['subject']
    template_name = claimed_row.get('template_name') or 'registration_confirmation'
    attempt_number = int(claimed_row.get('retry_count') or 0) + 1
    provider_label = (mail_params.get('provider') or 'disabled').strip().lower()

    try:
        text_body, html_body = render_email_template(template_name, context)
        result = send_email_via_provider(
            mail_params,
            to_email=claimed_row['recipient_email'],
            subject=claimed_row['subject'],
            text_body=text_body,
            html_body=html_body,
        )
        with db_transaction(db_params) as conn:
            NotificationOutboxModel.mark_sent(
                conn,
                notification_id,
                provider_name=result.provider_name,
                provider_message_id=result.provider_message_id,
                attempt_number=attempt_number,
            )
            return NotificationOutboxModel.get_by_id(conn, notification_id)
    except EmailDeliveryError as exc:
        with db_transaction(db_params) as conn:
            NotificationOutboxModel.mark_delivery_failure(
                conn,
                notification_id,
                provider_name=exc.provider_name or provider_label,
                error_code=exc.error_code,
                error_message=exc.safe_message,
                is_transient=exc.is_transient,
                current_retry_count=int(claimed_row.get('retry_count') or 0),
                max_retries=int(claimed_row.get('max_retries') or mail_params.get('max_retries') or 3),
                attempt_number=attempt_number,
            )
            return NotificationOutboxModel.get_by_id(conn, notification_id)
    except Exception as exc:
        with db_transaction(db_params) as conn:
            NotificationOutboxModel.mark_delivery_failure(
                conn,
                notification_id,
                provider_name=provider_label,
                error_code='DISPATCH_INTERNAL_ERROR',
                error_message=f'Notification dispatch error ({type(exc).__name__}).',
                is_transient=False,
                current_retry_count=int(claimed_row.get('retry_count') or 0),
                max_retries=int(claimed_row.get('max_retries') or mail_params.get('max_retries') or 3),
                attempt_number=attempt_number,
            )
            return NotificationOutboxModel.get_by_id(conn, notification_id)


def _schedule_or_dispatch(db_params: dict, mail_params: dict, notification_id: int) -> None:
    """Dispatch asynchronously in dev/prod or synchronously when async dispatch is disabled."""
    if mail_params.get('async_dispatch', True):
        worker = threading.Thread(
            target=dispatch_notification_by_id,
            args=(db_params, mail_params, notification_id),
            daemon=True,
        )
        worker.start()
    else:
        dispatch_notification_by_id(db_params, mail_params, notification_id)


def _dispatch_and_refresh_if_sync(
    db_params: dict, mail_params: dict, row: dict, created: bool
) -> dict:
    """Trigger dispatch and refresh row status when running synchronously."""
    if created or row.get('delivery_status') == 'pending':
        _schedule_or_dispatch(db_params, mail_params, int(row['id']))
        if not mail_params.get('async_dispatch', True):
            rconn = None
            try:
                rconn = get_db_connection(db_params)
                refreshed = NotificationOutboxModel.get_by_id(rconn, int(row['id']))
                if refreshed:
                    row = refreshed
            finally:
                if rconn is not None:
                    try:
                        rconn.close()
                    except Exception:
                        pass
    return _format_notification_row(row)


def process_due_notifications(db_params: dict, mail_params: dict, *, limit: int = 25) -> list[dict]:
    """Process all pending and retry-eligible due notifications from the DB outbox."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        due_ids = NotificationOutboxModel.find_due_notification_ids(conn, limit=limit)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    results = []
    for nid in due_ids:
        updated = dispatch_notification_by_id(db_params, mail_params, nid)
        if updated:
            results.append(_format_notification_row(updated))
    return results


def notify_registration_confirmed(
    db_params: dict,
    mail_params: dict,
    *,
    event_id: int,
    attendee_id: int | None,
    registration_code: str,
    full_name: str,
    email: str,
    ticket_type: str,
) -> dict | None:
    """
    Create and trigger a registration confirmation email using strictly approved DB event details.
    Must only be invoked AFTER the attendee registration transaction has committed.
    """
    conn = None
    event = None
    resolved_attendee_id = attendee_id
    try:
        conn = get_db_connection(db_params)
        event = EventModel.get_public_event(conn, event_id=event_id)
        if resolved_attendee_id is None:
            resolved_attendee_id = AttendeeModel.get_id_by_registration_code(conn, registration_code)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    if not event:
        logger.warning('Skipped registration acknowledgement: approved event not found event_id=%s', event_id)
        return None

    date_display, time_display = _format_event_schedule(event)
    venue_name = (event.get('venue_name') or '').strip() or 'Venue not yet specified by organizer'
    event_title = event['title']
    subject = f'Your Registration is Confirmed – {event_title}'
    context = {
        'attendee_name': full_name,
        'event_title': event_title,
        'event_code': event.get('event_code') or '',
        'registration_code': registration_code,
        'registration_status': 'CONFIRMED',
        'event_date_display': date_display,
        'event_time_display': time_display,
        'venue_name': venue_name,
        'ticket_type': ticket_type,
        'approved_event_notes': (event.get('description') or '').strip(),
        'organizer_contact': (mail_params.get('from_address') or '').strip(),
    }
    idem_key = _build_idempotency_key('REGISTRATION_ACK', event_id, resolved_attendee_id or registration_code, registration_code)

    with db_transaction(db_params) as wconn:
        row, created = NotificationOutboxModel.enqueue_idempotent(
            wconn,
            event_id=event_id,
            attendee_id=resolved_attendee_id,
            request_id=None,
            escalation_id=None,
            recipient_email=email,
            notification_type='REGISTRATION_ACK',
            channel='EMAIL',
            subject=subject,
            template_name='registration_confirmation',
            payload_summary=context,
            idempotency_key=idem_key,
            max_retries=int(mail_params.get('max_retries') or 3),
        )

    return _dispatch_and_refresh_if_sync(db_params, mail_params, row, created)


def notify_special_request_created(
    db_params: dict,
    mail_params: dict,
    *,
    special_request: dict,
) -> list[dict]:
    """
    Send:
    1. Attendee special-request acknowledgement (only if requester_email exists; never claims approval).
    2. Authorized staff alert email(s) (never sends sensitive accommodation notes or to unauthorized staff).
    """
    notifications_created: list[dict] = []
    event_id = int(special_request['event_id'])
    request_id = int(special_request['id'])
    request_ref = special_request.get('request_reference') or f'REQ-{request_id:05d}'

    conn = None
    event = None
    authorized_staff: list[dict] = []
    try:
        conn = get_db_connection(db_params)
        event = EventModel.get_public_event(conn, event_id=event_id)
        staff_candidates = AdminUserModel.list_staff_users(conn, event_id=event_id)
        # Prefer event-scoped EVENT_STAFF first, fallback to COORDINATOR/SUPER_ADMIN if none
        scoped_staff = [s for s in staff_candidates if s['role'] == 'EVENT_STAFF']
        authorized_staff = scoped_staff if scoped_staff else [
            s for s in staff_candidates if s['role'] in ('COORDINATOR', 'SUPER_ADMIN')
        ]
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    event_title = event['title'] if event else (special_request.get('event_title') or f'Event #{event_id}')
    admin_base = (mail_params.get('admin_base_url') or 'http://127.0.0.1:5173').rstrip('/')
    admin_link = f'{admin_base}/admin/requests'

    # 1. Attendee acknowledgement (non-medical, non-approved wording)
    attendee_email = special_request.get('requester_email')
    if attendee_email:
        attendee_name = special_request.get('attendee_name') or 'Attendee'
        ack_subject = f'We Have Received Your Special Request – {event_title}'
        ack_context = {
            'attendee_name': attendee_name,
            'event_title': event_title,
            'request_reference': request_ref,
            'status_label': 'Received – Pending Team Review',
        }
        ack_key = _build_idempotency_key('SPECIAL_REQUEST_RECEIVED', request_id)
        with db_transaction(db_params) as wconn:
            ack_row, ack_created = NotificationOutboxModel.enqueue_idempotent(
                wconn,
                event_id=event_id,
                attendee_id=special_request.get('attendee_id'),
                request_id=request_id,
                escalation_id=None,
                recipient_email=attendee_email,
                notification_type='SPECIAL_REQUEST_RECEIVED',
                channel='EMAIL',
                subject=ack_subject,
                template_name='special_request_acknowledgement',
                payload_summary=ack_context,
                idempotency_key=ack_key,
                max_retries=int(mail_params.get('max_retries') or 3),
            )
        if ack_created or ack_row.get('delivery_status') == 'pending':
            _schedule_or_dispatch(db_params, mail_params, int(ack_row['id']))
        notifications_created.append(_format_notification_row(ack_row))

    # 2. Authorized staff alert email(s)
    for staff in authorized_staff:
        staff_email = staff.get('email')
        if not staff_email:
            continue
        alert_subject = f'New Special Request ({request_ref}) – {event_title}'
        alert_context = {
            'recipient_name': staff.get('full_name') or 'Event Staff',
            'request_reference': request_ref,
            'event_title': event_title,
            'request_category': special_request.get('request_type') or 'OTHER',
            'priority': special_request.get('priority') or 'MEDIUM',
            'status_label': special_request.get('status') or 'UNASSIGNED',
            'created_at_display': special_request.get('created_at') or 'Just now',
            'admin_link': admin_link,
        }
        alert_key = _build_idempotency_key('STAFF_REQUEST_ALERT', request_id, staff['id'])
        with db_transaction(db_params) as wconn:
            st_row, st_created = NotificationOutboxModel.enqueue_idempotent(
                wconn,
                event_id=event_id,
                attendee_id=None,
                request_id=request_id,
                escalation_id=None,
                recipient_email=staff_email,
                notification_type='STAFF_REQUEST_ALERT',
                channel='EMAIL',
                subject=alert_subject,
                template_name='staff_special_request_alert',
                payload_summary=alert_context,
                idempotency_key=alert_key,
                max_retries=int(mail_params.get('max_retries') or 3),
            )
        if st_created or st_row.get('delivery_status') == 'pending':
            _schedule_or_dispatch(db_params, mail_params, int(st_row['id']))
        notifications_created.append(_format_notification_row(st_row))

    return notifications_created


def notify_escalation_created(
    db_params: dict,
    mail_params: dict,
    *,
    escalation: dict,
) -> list[dict]:
    """Notify authorized event coordinators about a newly created unanswered-question escalation."""
    event_id = int(escalation['event_id'])
    escalation_id = int(escalation['id'])
    esc_ref = escalation.get('escalation_reference') or f'ESC-{escalation_id:05d}'

    conn = None
    event = None
    coordinators: list[dict] = []
    try:
        conn = get_db_connection(db_params)
        event = EventModel.get_public_event(conn, event_id=event_id)
        staff_candidates = AdminUserModel.list_staff_users(conn, event_id=event_id)
        coordinators = [s for s in staff_candidates if s['role'] in ('COORDINATOR', 'SUPER_ADMIN')]
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    event_title = event['title'] if event else (escalation.get('event_title') or f'Event #{event_id}')
    admin_base = (mail_params.get('admin_base_url') or 'http://127.0.0.1:5173').rstrip('/')
    admin_link = f'{admin_base}/admin/requests'

    results: list[dict] = []
    for coord in coordinators:
        coord_email = coord.get('email')
        if not coord_email:
            continue
        subject = f'Unanswered Question Escalated ({esc_ref}) – {event_title}'
        context = {
            'recipient_name': coord.get('full_name') or 'Event Coordinator',
            'escalation_reference': esc_ref,
            'event_title': event_title,
            'question_category': escalation.get('question_category') or 'other_event_question',
            'escalation_reason': escalation.get('escalation_reason') or 'No approved FAQ answer found.',
            'status_label': escalation.get('status') or 'PENDING_ASSIGNMENT',
            'admin_link': admin_link,
        }
        idem_key = _build_idempotency_key('ESCALATION_CREATED', escalation_id, coord['id'])
        with db_transaction(db_params) as wconn:
            row, created = NotificationOutboxModel.enqueue_idempotent(
                wconn,
                event_id=event_id,
                attendee_id=None,
                request_id=None,
                escalation_id=escalation_id,
                recipient_email=coord_email,
                notification_type='ESCALATION_CREATED',
                channel='EMAIL',
                subject=subject,
                template_name='escalation_notification',
                payload_summary=context,
                idempotency_key=idem_key,
                max_retries=int(mail_params.get('max_retries') or 3),
            )
        if created or row.get('delivery_status') == 'pending':
            _schedule_or_dispatch(db_params, mail_params, int(row['id']))
        results.append(_format_notification_row(row))
    return results


def notify_staff_assignment(
    db_params: dict,
    mail_params: dict,
    *,
    entity_type: str,
    record: dict,
    assigned_staff: dict,
    assignment_marker: str | None = None,
) -> dict | None:
    """Notify newly assigned/reassigned authorized staff member."""
    if not assigned_staff or not assigned_staff.get('email'):
        return None
    event_id = int(record['event_id'])
    if assigned_staff.get('assigned_event_id') is not None and int(assigned_staff['assigned_event_id']) != event_id:
        logger.warning('Blocked cross-event assignment email staff_id=%s event_id=%s', assigned_staff.get('id'), event_id)
        return None

    is_escalation = entity_type == 'ESCALATION'
    item_id = int(record['id'])
    item_ref = (
        record.get('escalation_reference') or f'ESC-{item_id:05d}'
        if is_escalation
        else record.get('request_reference') or f'REQ-{item_id:05d}'
    )
    event_title = record.get('event_title') or f'Event #{event_id}'
    admin_base = (mail_params.get('admin_base_url') or 'http://127.0.0.1:5173').rstrip('/')
    admin_link = f'{admin_base}/admin/requests'

    subject = f'Assigned {item_ref} – {event_title}'
    context = {
        'recipient_name': assigned_staff.get('full_name') or 'Event Staff',
        'entity_label': 'question escalation' if is_escalation else 'special request',
        'item_reference': item_ref,
        'event_title': event_title,
        'item_category': record.get('question_category') if is_escalation else record.get('request_type'),
        'status_label': record.get('status') or 'ASSIGNED',
        'admin_link': admin_link,
    }
    idem_key = _build_idempotency_key(
        'REQUEST_ASSIGNED',
        entity_type,
        item_id,
        assigned_staff['id'],
        assignment_marker or record.get('updated_at') or '',
    )
    with db_transaction(db_params) as wconn:
        row, created = NotificationOutboxModel.enqueue_idempotent(
            wconn,
            event_id=event_id,
            attendee_id=None,
            request_id=None if is_escalation else item_id,
            escalation_id=item_id if is_escalation else None,
            recipient_email=assigned_staff['email'],
            notification_type='REQUEST_ASSIGNED',
            channel='EMAIL',
            subject=subject,
            template_name='request_assignment_notification',
            payload_summary=context,
            idempotency_key=idem_key,
            max_retries=int(mail_params.get('max_retries') or 3),
        )
    return _dispatch_and_refresh_if_sync(db_params, mail_params, row, created)


def notify_special_request_status_update(
    db_params: dict,
    mail_params: dict,
    *,
    special_request: dict,
    new_status: str,
) -> dict | None:
    """
    Notify attendee of special-request status updates using accurate status terminology.
    Never exposes internal staff notes or claims approval unless status == 'APPROVED'.
    """
    attendee_email = special_request.get('requester_email')
    if not attendee_email or new_status not in REQUEST_STATUS_ATTENDEE_LABELS:
        return None

    request_id = int(special_request['id'])
    event_id = int(special_request['event_id'])
    request_ref = special_request.get('request_reference') or f'REQ-{request_id:05d}'
    event_title = special_request.get('event_title') or f'Event #{event_id}'
    status_message, status_guidance = REQUEST_STATUS_ATTENDEE_LABELS[new_status]

    subject = f'Special Request Update ({request_ref}) – {event_title}'
    context = {
        'attendee_name': special_request.get('attendee_name') or 'Attendee',
        'request_reference': request_ref,
        'event_title': event_title,
        'status_message': status_message,
        'status_guidance': status_guidance,
    }
    idem_key = _build_idempotency_key(
        'REQUEST_STATUS_UPDATE',
        request_id,
        new_status,
        special_request.get('updated_at') or '',
    )
    with db_transaction(db_params) as wconn:
        row, created = NotificationOutboxModel.enqueue_idempotent(
            wconn,
            event_id=event_id,
            attendee_id=special_request.get('attendee_id'),
            request_id=request_id,
            escalation_id=None,
            recipient_email=attendee_email,
            notification_type='REQUEST_STATUS_UPDATE',
            channel='EMAIL',
            subject=subject,
            template_name='request_status_update',
            payload_summary=context,
            idempotency_key=idem_key,
            max_retries=int(mail_params.get('max_retries') or 3),
        )
    return _dispatch_and_refresh_if_sync(db_params, mail_params, row, created)


def list_admin_notifications(db_params: dict, admin: dict, filters: dict) -> dict:
    scoped_event_id = admin.get('assigned_event_id')
    if scoped_event_id is not None and filters.get('event_id') is not None:
        assert_event_access(admin, filters['event_id'])

    query_filters = {**filters, 'scoped_event_id': scoped_event_id}
    conn = None
    try:
        conn = get_db_connection(db_params)
        rows, total = NotificationOutboxModel.list_paginated(conn, query_filters)
        summary = NotificationOutboxModel.get_summary_counts(conn, scoped_event_id=scoped_event_id)
        page = filters['page']
        page_size = filters['page_size']
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return {
            'notifications': [_format_notification_row(r) for r in rows],
            'pagination': {
                'page': page,
                'limit': page_size,
                'page_size': page_size,
                'total': total,
                'total_items': total,
                'total_pages': total_pages,
            },
            'summary': summary,
        }
    except pymysql.Error as exc:
        logger.error('Database error listing notifications error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_admin_notification_summary(db_params: dict, admin: dict) -> dict:
    scoped_event_id = admin.get('assigned_event_id')
    conn = None
    try:
        conn = get_db_connection(db_params)
        return NotificationOutboxModel.get_summary_counts(conn, scoped_event_id=scoped_event_id)
    except pymysql.Error as exc:
        logger.error('Database error fetching notification summary error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_admin_notification_detail(db_params: dict, admin: dict, notification_id: int) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        row = NotificationOutboxModel.get_by_id(conn, notification_id)
        if not row:
            raise NotificationNotFoundError()
        assert_event_access(admin, int(row['event_id']))
        attempts = NotificationOutboxModel.list_attempts(conn, notification_id)
        return {
            'notification': _format_notification_row(row),
            'attempts': [_format_attempt(a) for a in attempts],
        }
    except (NotificationNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error fetching notification detail error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def retry_admin_notification(
    db_params: dict,
    mail_params: dict,
    admin: dict,
    notification_id: int,
) -> dict:
    """Safely retry a failed/retry_scheduled/pending notification honoring idempotency and max_retries."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        existing = NotificationOutboxModel.get_by_id(conn, notification_id)
        if not existing:
            raise NotificationNotFoundError()
        assert_event_access(admin, int(existing['event_id']))
    except (NotificationNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    status = existing['delivery_status']
    if status == 'sent':
        raise NotificationRetryNotAllowedError('This notification has already been sent.')
    if status == 'cancelled':
        raise NotificationRetryNotAllowedError('Cancelled notifications cannot be retried.')
    if int(existing.get('retry_count') or 0) >= int(existing.get('max_retries') or 3):
        raise NotificationRetryNotAllowedError(
            'This notification has reached the maximum allowed retry attempts.'
        )

    updated = dispatch_notification_by_id(
        db_params, mail_params, notification_id, allow_manual_retry=True
    )
    attempts = []
    conn = get_db_connection(db_params)
    try:
        attempts = NotificationOutboxModel.list_attempts(conn, notification_id)
    finally:
        conn.close()

    return {
        'notification': _format_notification_row(updated or existing),
        'attempts': [_format_attempt(a) for a in attempts],
    }
