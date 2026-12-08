from datetime import date, datetime, timezone
import hashlib
import json
import math
from flask import current_app, has_app_context
import pymysql
from app.db import db_transaction, get_db_connection
from app.models.admin_user import AdminUserModel
from app.models.request_routing import RequestRoutingModel
from app.services.notification_service import (
    notify_escalation_created,
    notify_special_request_created,
    notify_special_request_status_update,
    notify_staff_assignment,
)
from app.utils.auth import assert_event_access
from app.utils.errors import (
    AuthorizationError,
    DatabaseOperationError,
    EscalationNotFoundError,
    InvalidStatusTransitionError,
    RequestNotFoundError,
    ValidationError,
)
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _resolve_mail_params(mail_params: dict | None = None) -> dict:
    if mail_params is not None:
        return mail_params
    if has_app_context():
        return current_app.config.get('MAIL_PARAMS', {})
    return {'provider': 'disabled', 'async_dispatch': False}

# Category mapping from Phase 6 AI extraction -> special_requests.request_type + routing metadata
CATEGORY_ROUTING_MAP = {
    'wheelchair_access': {'request_type': 'ACCESSIBILITY', 'priority': 'HIGH', 'target_role': 'EVENT_STAFF'},
    'mobility_assistance': {'request_type': 'MOBILITY', 'priority': 'HIGH', 'target_role': 'EVENT_STAFF'},
    'visual_accessibility': {'request_type': 'VISUAL_HEARING', 'priority': 'HIGH', 'target_role': 'EVENT_STAFF'},
    'hearing_accessibility': {'request_type': 'VISUAL_HEARING', 'priority': 'HIGH', 'target_role': 'EVENT_STAFF'},
    'communication_support': {'request_type': 'LANGUAGE', 'priority': 'HIGH', 'target_role': 'EVENT_STAFF'},
    'dietary_accommodation': {'request_type': 'DIETARY', 'priority': 'MEDIUM', 'target_role': 'EVENT_STAFF'},
    'other_accommodation': {'request_type': 'OTHER', 'priority': 'MEDIUM', 'target_role': 'COORDINATOR'},
    'unclear': {'request_type': 'OTHER', 'priority': 'MEDIUM', 'target_role': 'COORDINATOR'},
}

CONFIDENCE_BAND_SCORE = {
    'high': 0.920,
    'medium': 0.720,
    'low': 0.450,
}

SPECIAL_REQUEST_TRANSITIONS = {
    'PENDING': {'PENDING_REVIEW', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED'},
    'PENDING_REVIEW': {'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED'},
    'UNASSIGNED': {'PENDING_REVIEW', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED'},
    'IN_REVIEW': {'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED', 'CLOSED'},
    'ASSIGNED': {'IN_REVIEW', 'IN_PROGRESS', 'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED', 'CLOSED'},
    'IN_PROGRESS': {'AWAITING_ATTENDEE', 'APPROVED', 'REJECTED', 'RESOLVED', 'FULFILLED', 'CLOSED'},
    'AWAITING_ATTENDEE': {'IN_PROGRESS', 'APPROVED', 'REJECTED', 'RESOLVED', 'CLOSED'},
    'APPROVED': {'IN_PROGRESS', 'FULFILLED', 'RESOLVED', 'CLOSED'},
    'RESOLVED': {'CLOSED', 'FULFILLED'},
    'FULFILLED': {'CLOSED'},
    'REJECTED': {'CLOSED'},
    'CLOSED': set(),
}

ESCALATION_TRANSITIONS = {
    'OPEN': {'ASSIGNED', 'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED', 'RESOLVED', 'DISMISSED'},
    'UNANSWERED': {'PENDING_ASSIGNMENT', 'ASSIGNED', 'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED', 'RESOLVED', 'DISMISSED'},
    'PENDING_ASSIGNMENT': {'ASSIGNED', 'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED', 'RESOLVED', 'DISMISSED'},
    'ASSIGNED': {'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED', 'RESOLVED', 'DISMISSED', 'CLOSED'},
    'IN_PROGRESS': {'AWAITING_CLARIFICATION', 'ANSWERED', 'RESOLVED', 'DISMISSED', 'CLOSED'},
    'AWAITING_CLARIFICATION': {'IN_PROGRESS', 'ANSWERED', 'RESOLVED', 'DISMISSED', 'CLOSED'},
    'ANSWERED': {'RESOLVED', 'CLOSED'},
    'RESOLVED': {'CLOSED'},
    'DISMISSED': {'CLOSED'},
    'CLOSED': set(),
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


def _format_special_request(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'request_reference': row.get('request_reference') or f"REQ-{int(row['id']):05d}",
        'event_id': int(row['event_id']),
        'event_title': row.get('event_title'),
        'event_code': row.get('event_code'),
        'attendee_id': int(row['attendee_id']) if row.get('attendee_id') is not None else None,
        'registration_code': row.get('registration_code'),
        'attendee_name': row.get('attendee_name'),
        'requester_email': row.get('requester_email') or row.get('attendee_email'),
        'request_type': row['request_type'],
        'requirement_category': row.get('requirement_category'),
        'description': row['description'],
        'original_request_text': row.get('original_request_text') or row['description'],
        'source_channel': row['source_channel'],
        'source_reference': row.get('source_reference'),
        'ai_confidence': float(row['ai_confidence']) if row.get('ai_confidence') is not None else None,
        'priority': row['priority'],
        'status': row['status'],
        'coordinator_notes': row.get('coordinator_notes'),
        'assigned_staff_id': int(row['assigned_staff_id']) if row.get('assigned_staff_id') is not None else None,
        'assigned_staff_name': row.get('assigned_staff_name'),
        'assigned_staff_role': row.get('assigned_staff_role'),
        'analysis_id': int(row['analysis_id']) if row.get('analysis_id') is not None else None,
        'reviewed_by': int(row['reviewed_by']) if row.get('reviewed_by') is not None else None,
        'reviewed_by_name': row.get('reviewed_by_name'),
        'reviewed_at': _iso_str(row.get('reviewed_at')),
        'created_at': _iso_str(row.get('created_at')),
        'updated_at': _iso_str(row.get('updated_at')),
    }


def _format_escalation(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'escalation_reference': row.get('escalation_reference') or f"ESC-{int(row['id']):05d}",
        'event_id': int(row['event_id']),
        'event_title': row.get('event_title'),
        'event_code': row.get('event_code'),
        'attendee_id': int(row['attendee_id']) if row.get('attendee_id') is not None else None,
        'registration_code': row.get('registration_code'),
        'attendee_name': row.get('attendee_name'),
        'session_id': row['session_id'],
        'requester_email': row.get('requester_email') or row.get('attendee_email'),
        'user_question': row['user_question'],
        'question_category': row['question_category'],
        'escalation_reason': row['escalation_reason'],
        'ai_confidence': float(row['ai_confidence']) if row.get('ai_confidence') is not None else None,
        'status': row['status'],
        'resolution_notes': row.get('resolution_notes'),
        'assigned_to': int(row['assigned_to']) if row.get('assigned_to') is not None else None,
        'assigned_staff_name': row.get('assigned_staff_name'),
        'assigned_staff_role': row.get('assigned_staff_role'),
        'resolved_at': _iso_str(row.get('resolved_at')),
        'created_at': _iso_str(row.get('created_at')),
        'updated_at': _iso_str(row.get('updated_at')),
    }


def _format_history_entry(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'entity_type': row['entity_type'],
        'entity_id': int(row['entity_id']),
        'actor_admin_id': int(row['actor_admin_id']) if row.get('actor_admin_id') is not None else None,
        'actor_name': row.get('actor_name') or 'System Automation',
        'actor_role': row.get('actor_role') or 'SYSTEM',
        'action': row['action'],
        'previous_value': row.get('previous_value'),
        'new_value': row.get('new_value'),
        'created_at': _iso_str(row.get('created_at')),
    }


def _format_internal_note(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'entity_type': row['entity_type'],
        'entity_id': int(row['entity_id']),
        'author_admin_id': int(row['author_admin_id']),
        'author_name': row['author_name'],
        'author_role': row['author_role'],
        'note_text': row['note_text'],
        'created_at': _iso_str(row.get('created_at')),
        'updated_at': _iso_str(row.get('updated_at')),
    }


def _format_internal_alert(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'event_id': int(row['event_id']),
        'event_title': row.get('event_title'),
        'entity_type': row['entity_type'],
        'entity_id': int(row['entity_id']),
        'target_role': row['target_role'],
        'target_admin_id': int(row['target_admin_id']) if row.get('target_admin_id') is not None else None,
        'target_admin_name': row.get('target_admin_name'),
        'title': row['title'],
        'is_read': bool(row['is_read']),
        'created_at': _iso_str(row.get('created_at')),
    }


def _build_idempotency_key(*parts: object) -> str:
    digest = hashlib.sha256('|'.join(str(p or '') for p in parts).encode('utf-8')).hexdigest()
    return digest[:64]


def route_special_requests_from_analysis(
    db_params: dict,
    *,
    event_id: int,
    attendee_id: int | None,
    requester_email: str | None,
    source_channel: str,
    source_reference: str | None,
    original_request_text: str,
    analysis_id: int | None,
    validation_result: dict,
) -> list[dict]:
    """
    Create idempotent special_requests, internal alerts, and CREATED audit history
    from a COMPLETED, schema-validated Phase 6 requirement extraction result.
    Never auto-approves requests and never runs on FAILED analyses.
    """
    if validation_result.get('analysis_status') != 'COMPLETED':
        return []

    ra = validation_result.get('requirement_analysis') or {}
    items = ra.get('requirements') or []
    if not items:
        return []

    created_records: list[dict] = []
    newly_created: list[dict] = []
    with db_transaction(db_params) as conn:
        for idx, item in enumerate(items):
            category = item.get('category', 'other_accommodation')
            if category == 'none':
                continue
            mapping = CATEGORY_ROUTING_MAP.get(category, CATEGORY_ROUTING_MAP['other_accommodation'])
            conf_band = item.get('confidence_band', 'medium')
            ai_confidence = CONFIDENCE_BAND_SCORE.get(conf_band, 0.720)
            description = (item.get('description') or original_request_text or '').strip()[:2000]
            if not description:
                continue

            initial_status = 'PENDING_REVIEW' if category == 'unclear' else 'UNASSIGNED'
            idem_key = _build_idempotency_key(
                'SPECIAL_REQUEST',
                event_id,
                source_channel,
                source_reference or analysis_id,
                idx,
                category,
                description[:120],
            )
            row, created = RequestRoutingModel.create_special_request_idempotent(
                conn,
                event_id=event_id,
                attendee_id=attendee_id,
                requester_email=requester_email,
                request_type=mapping['request_type'],
                requirement_category=category,
                description=description,
                original_request_text=original_request_text,
                source_channel=source_channel,
                source_reference=source_reference,
                ai_confidence=ai_confidence,
                priority=mapping['priority'],
                status=initial_status,
                analysis_id=analysis_id,
                idempotency_key=idem_key,
            )
            if created:
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=int(row['id']),
                    actor_admin_id=None,
                    action='CREATED',
                    previous_value=None,
                    new_value=f"{row['request_type']} ({row['status']})",
                )
                RequestRoutingModel.create_internal_alert_idempotent(
                    conn,
                    event_id=event_id,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=int(row['id']),
                    target_role=mapping['target_role'],
                    target_admin_id=None,
                    title=f"New {row['request_type']} request ({row['request_reference']}) requires staff assignment",
                    idempotency_key=_build_idempotency_key('ALERT_SR', row['id']),
                )
                hydrated = RequestRoutingModel.get_special_request_by_id(conn, int(row['id'])) or row
                newly_created.append(_format_special_request(hydrated))
            created_records.append(_format_special_request(row))

    mail_cfg = _resolve_mail_params()
    for sr_item in newly_created:
        try:
            notify_special_request_created(db_params, mail_cfg, special_request=sr_item)
        except Exception as exc:
            logger.warning('Special request notification dispatch failed type=%s', type(exc).__name__)

    return created_records


def route_escalation_from_chat(
    db_params: dict,
    *,
    event_id: int,
    attendee_id: int | None,
    session_id: str,
    requester_email: str | None,
    user_question: str,
    question_category: str,
    escalation_reason: str,
    ai_confidence: float | None = None,
    trusted_ai_output: bool = True,
) -> dict | None:
    """
    Create an idempotent escalation record, initial audit entry, and coordinator alert
    when a validated FAQ chat result determines human escalation is required.
    Refuses to create trusted escalation records from malformed/untrusted LLM payloads.
    """
    if not trusted_ai_output:
        logger.warning('Skipped escalation creation due to untrusted/malformed AI output event_id=%s', event_id)
        return None

    normalized_question = ' '.join((user_question or '').strip().lower().split())
    if not normalized_question:
        return None

    idem_key = _build_idempotency_key('ESCALATION', event_id, session_id, normalized_question[:240])
    created_escalation = False
    formatted_escalation = None
    with db_transaction(db_params) as conn:
        row, created = RequestRoutingModel.create_escalation_idempotent(
            conn,
            event_id=event_id,
            attendee_id=attendee_id,
            session_id=session_id,
            requester_email=requester_email,
            user_question=user_question.strip(),
            question_category=(question_category or 'out_of_scope')[:80],
            escalation_reason=(escalation_reason or 'No approved FAQ information available.')[:255],
            ai_confidence=ai_confidence,
            status='PENDING_ASSIGNMENT',
            idempotency_key=idem_key,
        )
        if created:
            created_escalation = True
            RequestRoutingModel.record_activity_history(
                conn,
                entity_type='ESCALATION',
                entity_id=int(row['id']),
                actor_admin_id=None,
                action='CREATED',
                previous_value=None,
                new_value=f"{row['question_category']} ({row['status']})",
            )
            RequestRoutingModel.create_internal_alert_idempotent(
                conn,
                event_id=event_id,
                entity_type='ESCALATION',
                entity_id=int(row['id']),
                target_role='COORDINATOR',
                target_admin_id=None,
                title=f"Unanswered question escalated ({row['escalation_reference']})",
                idempotency_key=_build_idempotency_key('ALERT_ESC', row['id']),
            )
        hydrated = RequestRoutingModel.get_escalation_by_id(conn, int(row['id'])) or row
        formatted_escalation = _format_escalation(hydrated)

    if created_escalation and formatted_escalation:
        try:
            notify_escalation_created(
                db_params, _resolve_mail_params(), escalation=formatted_escalation
            )
        except Exception as exc:
            logger.warning('Escalation notification dispatch failed type=%s', type(exc).__name__)

    return formatted_escalation


def list_special_requests(db_params: dict, admin: dict, filters: dict) -> dict:
    scoped_event_id = admin.get('assigned_event_id')
    if scoped_event_id is not None and filters.get('event_id') is not None:
        assert_event_access(admin, filters['event_id'])

    query_filters = {**filters, 'scoped_event_id': scoped_event_id}
    conn = None
    try:
        conn = get_db_connection(db_params)
        rows, total = RequestRoutingModel.list_special_requests_paginated(conn, query_filters)
        aggregates = RequestRoutingModel.get_routing_aggregates(conn, scoped_event_id=scoped_event_id)
        page = filters['page']
        page_size = filters['page_size']
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        formatted = [_format_special_request(r) for r in rows]
        return {
            'items': formatted,
            'requests': formatted,
            'pagination': {
                'page': page,
                'limit': page_size,
                'page_size': page_size,
                'total': total,
                'total_items': total,
                'total_pages': total_pages,
            },
            'summary': aggregates,
        }
    except pymysql.Error as exc:
        logger.error('Database error listing special requests error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_special_request_detail(db_params: dict, admin: dict, request_id: int) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        row = RequestRoutingModel.get_special_request_by_id(conn, request_id)
        if not row:
            raise RequestNotFoundError()
        assert_event_access(admin, int(row['event_id']))
        notes = RequestRoutingModel.list_internal_notes(conn, entity_type='SPECIAL_REQUEST', entity_id=request_id)
        history = RequestRoutingModel.list_activity_history(conn, entity_type='SPECIAL_REQUEST', entity_id=request_id)
        return {
            'request': _format_special_request(row),
            'internal_notes': [_format_internal_note(n) for n in notes],
            'activity_history': [_format_history_entry(h) for h in history],
        }
    except (RequestNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error getting request detail error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def assign_special_request(db_params: dict, admin: dict, request_id: int, staff_id: int) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_special_request_by_id(conn, request_id)
            if not existing:
                raise RequestNotFoundError()
            event_id = int(existing['event_id'])
            assert_event_access(admin, event_id)

            staff = AdminUserModel.find_by_id(conn, staff_id)
            if not staff or not staff.get('is_active'):
                raise ValidationError(
                    message='Selected staff member does not exist or is inactive.',
                    details=[{'field': 'assigned_staff_id', 'issue': 'Active staff user not found.'}],
                    fields={'assigned_staff_id': 'Active staff user not found.'},
                )
            if staff.get('assigned_event_id') is not None and int(staff['assigned_event_id']) != event_id:
                raise ValidationError(
                    message='Selected staff member is scoped to a different event.',
                    details=[{'field': 'assigned_staff_id', 'issue': 'Staff user cannot access this event.'}],
                    fields={'assigned_staff_id': 'Staff user cannot access this event.'},
                )

            prev_staff = existing.get('assigned_staff_name') or (
                f"Staff#{existing['assigned_staff_id']}" if existing.get('assigned_staff_id') else 'Unassigned'
            )
            current_status = existing['status']
            new_status = 'ASSIGNED' if current_status in ('PENDING', 'PENDING_REVIEW', 'UNASSIGNED') else None

            RequestRoutingModel.update_special_request_assignment(
                conn,
                request_id,
                assigned_staff_id=staff_id,
                status=new_status,
            )
            RequestRoutingModel.record_activity_history(
                conn,
                entity_type='SPECIAL_REQUEST',
                entity_id=request_id,
                actor_admin_id=admin['id'],
                action='ASSIGNED' if existing.get('assigned_staff_id') is None else 'REASSIGNED',
                previous_value=prev_staff,
                new_value=staff['full_name'],
            )
            if new_status is not None and new_status != current_status:
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=request_id,
                    actor_admin_id=admin['id'],
                    action='STATUS_CHANGED',
                    previous_value=current_status,
                    new_value=new_status,
                )

            RequestRoutingModel.create_internal_alert_idempotent(
                conn,
                event_id=event_id,
                entity_type='SPECIAL_REQUEST',
                entity_id=request_id,
                target_role=staff['role'],
                target_admin_id=int(staff['id']),
                title=f"Assigned special request {existing.get('request_reference') or request_id} to {staff['full_name']}",
                idempotency_key=_build_idempotency_key('ALERT_ASSIGN_SR', request_id, staff['id'], existing.get('updated_at')),
            )

            updated = RequestRoutingModel.get_special_request_by_id(conn, request_id)
            formatted_req = _format_special_request(updated)
            assignment_marker = str(existing.get('updated_at') or '')
    except (RequestNotFoundError, AuthorizationError, ValidationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error assigning special request error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc

    try:
        notify_staff_assignment(
            db_params,
            _resolve_mail_params(),
            entity_type='SPECIAL_REQUEST',
            record=formatted_req,
            assigned_staff=staff,
            assignment_marker=assignment_marker,
        )
    except Exception as exc:
        logger.warning('Assignment notification dispatch failed type=%s', type(exc).__name__)
    return {'request': formatted_req}


def update_special_request_status(
    db_params: dict,
    admin: dict,
    request_id: int,
    *,
    new_status: str,
    notes: str | None = None,
) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_special_request_by_id(conn, request_id)
            if not existing:
                raise RequestNotFoundError()
            assert_event_access(admin, int(existing['event_id']))

            current_status = existing['status']
            if new_status == current_status and notes is None:
                return {'request': _format_special_request(existing)}

            if new_status != current_status:
                allowed = SPECIAL_REQUEST_TRANSITIONS.get(current_status, set())
                if new_status not in allowed:
                    raise InvalidStatusTransitionError(
                        f'Cannot transition special request from {current_status} to {new_status}.'
                    )

            RequestRoutingModel.update_special_request_status(
                conn,
                request_id,
                status=new_status,
                reviewed_by=admin['id'],
                coordinator_notes=notes,
            )
            if new_status != current_status:
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=request_id,
                    actor_admin_id=admin['id'],
                    action='STATUS_CHANGED',
                    previous_value=current_status,
                    new_value=new_status,
                )
            if notes is not None:
                RequestRoutingModel.create_internal_note(
                    conn,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=request_id,
                    author_admin_id=admin['id'],
                    note_text=notes,
                )
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='SPECIAL_REQUEST',
                    entity_id=request_id,
                    actor_admin_id=admin['id'],
                    action='NOTE_ADDED',
                    previous_value=None,
                    new_value=notes[:180],
                )

            updated = RequestRoutingModel.get_special_request_by_id(conn, request_id)
            formatted_req = _format_special_request(updated)
            status_changed = new_status != current_status
    except (RequestNotFoundError, AuthorizationError, InvalidStatusTransitionError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error updating special request status error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc

    if status_changed:
        try:
            notify_special_request_status_update(
                db_params,
                _resolve_mail_params(),
                special_request=formatted_req,
                new_status=new_status,
            )
        except Exception as exc:
            logger.warning('Status update notification dispatch failed type=%s', type(exc).__name__)

    return {'request': formatted_req}


def add_special_request_note(db_params: dict, admin: dict, request_id: int, note_text: str) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_special_request_by_id(conn, request_id)
            if not existing:
                raise RequestNotFoundError()
            assert_event_access(admin, int(existing['event_id']))

            note = RequestRoutingModel.create_internal_note(
                conn,
                entity_type='SPECIAL_REQUEST',
                entity_id=request_id,
                author_admin_id=admin['id'],
                note_text=note_text,
            )
            RequestRoutingModel.record_activity_history(
                conn,
                entity_type='SPECIAL_REQUEST',
                entity_id=request_id,
                actor_admin_id=admin['id'],
                action='NOTE_ADDED',
                previous_value=None,
                new_value=note_text[:180],
            )
            return {'note': _format_internal_note(note)}
    except (RequestNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error adding special request note error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc


def get_special_request_history(db_params: dict, admin: dict, request_id: int) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        existing = RequestRoutingModel.get_special_request_by_id(conn, request_id)
        if not existing:
            raise RequestNotFoundError()
        assert_event_access(admin, int(existing['event_id']))
        history = RequestRoutingModel.list_activity_history(conn, entity_type='SPECIAL_REQUEST', entity_id=request_id)
        return {'history': [_format_history_entry(h) for h in history]}
    except (RequestNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error fetching special request history error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def list_escalations(db_params: dict, admin: dict, filters: dict) -> dict:
    scoped_event_id = admin.get('assigned_event_id')
    if scoped_event_id is not None and filters.get('event_id') is not None:
        assert_event_access(admin, filters['event_id'])

    query_filters = {**filters, 'scoped_event_id': scoped_event_id}
    conn = None
    try:
        conn = get_db_connection(db_params)
        rows, total = RequestRoutingModel.list_escalations_paginated(conn, query_filters)
        aggregates = RequestRoutingModel.get_routing_aggregates(conn, scoped_event_id=scoped_event_id)
        page = filters['page']
        page_size = filters['page_size']
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        formatted_esc = [_format_escalation(r) for r in rows]
        return {
            'items': formatted_esc,
            'escalations': formatted_esc,
            'pagination': {
                'page': page,
                'limit': page_size,
                'page_size': page_size,
                'total': total,
                'total_items': total,
                'total_pages': total_pages,
            },
            'summary': aggregates,
        }
    except pymysql.Error as exc:
        logger.error('Database error listing escalations error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_escalation_detail(db_params: dict, admin: dict, escalation_id: int) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        row = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
        if not row:
            raise EscalationNotFoundError()
        assert_event_access(admin, int(row['event_id']))
        notes = RequestRoutingModel.list_internal_notes(conn, entity_type='ESCALATION', entity_id=escalation_id)
        history = RequestRoutingModel.list_activity_history(conn, entity_type='ESCALATION', entity_id=escalation_id)
        return {
            'escalation': _format_escalation(row),
            'internal_notes': [_format_internal_note(n) for n in notes],
            'activity_history': [_format_history_entry(h) for h in history],
        }
    except (EscalationNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error fetching escalation detail error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def assign_escalation(db_params: dict, admin: dict, escalation_id: int, staff_id: int) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
            if not existing:
                raise EscalationNotFoundError()
            event_id = int(existing['event_id'])
            assert_event_access(admin, event_id)

            staff = AdminUserModel.find_by_id(conn, staff_id)
            if not staff or not staff.get('is_active'):
                raise ValidationError(
                    message='Selected coordinator or staff member does not exist or is inactive.',
                    details=[{'field': 'assigned_staff_id', 'issue': 'Active staff user not found.'}],
                    fields={'assigned_staff_id': 'Active staff user not found.'},
                )
            if staff.get('assigned_event_id') is not None and int(staff['assigned_event_id']) != event_id:
                raise ValidationError(
                    message='Selected staff member is scoped to a different event.',
                    details=[{'field': 'assigned_staff_id', 'issue': 'Staff user cannot access this event.'}],
                    fields={'assigned_staff_id': 'Staff user cannot access this event.'},
                )

            prev_staff = existing.get('assigned_staff_name') or (
                f"Staff#{existing['assigned_to']}" if existing.get('assigned_to') else 'Unassigned'
            )
            current_status = existing['status']
            new_status = 'ASSIGNED' if current_status in ('OPEN', 'UNANSWERED', 'PENDING_ASSIGNMENT') else None

            RequestRoutingModel.update_escalation_assignment(
                conn,
                escalation_id,
                assigned_to=staff_id,
                status=new_status,
            )
            RequestRoutingModel.record_activity_history(
                conn,
                entity_type='ESCALATION',
                entity_id=escalation_id,
                actor_admin_id=admin['id'],
                action='ASSIGNED' if existing.get('assigned_to') is None else 'REASSIGNED',
                previous_value=prev_staff,
                new_value=staff['full_name'],
            )
            if new_status is not None and new_status != current_status:
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='ESCALATION',
                    entity_id=escalation_id,
                    actor_admin_id=admin['id'],
                    action='STATUS_CHANGED',
                    previous_value=current_status,
                    new_value=new_status,
                )

            RequestRoutingModel.create_internal_alert_idempotent(
                conn,
                event_id=event_id,
                entity_type='ESCALATION',
                entity_id=escalation_id,
                target_role=staff['role'],
                target_admin_id=int(staff['id']),
                title=f"Assigned escalation {existing.get('escalation_reference') or escalation_id} to {staff['full_name']}",
                idempotency_key=_build_idempotency_key('ALERT_ASSIGN_ESC', escalation_id, staff['id'], existing.get('updated_at')),
            )

            updated = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
            formatted_esc = _format_escalation(updated)
            assignment_marker = str(existing.get('updated_at') or '')
    except (EscalationNotFoundError, AuthorizationError, ValidationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error assigning escalation error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc

    try:
        notify_staff_assignment(
            db_params,
            _resolve_mail_params(),
            entity_type='ESCALATION',
            record=formatted_esc,
            assigned_staff=staff,
            assignment_marker=assignment_marker,
        )
    except Exception as exc:
        logger.warning('Escalation assignment notification dispatch failed type=%s', type(exc).__name__)

    return {'escalation': formatted_esc}


def update_escalation_status(
    db_params: dict,
    admin: dict,
    escalation_id: int,
    *,
    new_status: str,
    notes: str | None = None,
) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
            if not existing:
                raise EscalationNotFoundError()
            assert_event_access(admin, int(existing['event_id']))

            current_status = existing['status']
            if new_status == current_status and notes is None:
                return {'escalation': _format_escalation(existing)}

            if new_status != current_status:
                allowed = ESCALATION_TRANSITIONS.get(current_status, set())
                if new_status not in allowed:
                    raise InvalidStatusTransitionError(
                        f'Cannot transition escalation from {current_status} to {new_status}.'
                    )

            RequestRoutingModel.update_escalation_status(
                conn,
                escalation_id,
                status=new_status,
                resolution_notes=notes,
            )
            if new_status != current_status:
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='ESCALATION',
                    entity_id=escalation_id,
                    actor_admin_id=admin['id'],
                    action='STATUS_CHANGED',
                    previous_value=current_status,
                    new_value=new_status,
                )
            if notes is not None:
                RequestRoutingModel.create_internal_note(
                    conn,
                    entity_type='ESCALATION',
                    entity_id=escalation_id,
                    author_admin_id=admin['id'],
                    note_text=notes,
                )
                RequestRoutingModel.record_activity_history(
                    conn,
                    entity_type='ESCALATION',
                    entity_id=escalation_id,
                    actor_admin_id=admin['id'],
                    action='NOTE_ADDED',
                    previous_value=None,
                    new_value=notes[:180],
                )

            updated = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
            return {'escalation': _format_escalation(updated)}
    except (EscalationNotFoundError, AuthorizationError, InvalidStatusTransitionError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error updating escalation status error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc


def add_escalation_note(db_params: dict, admin: dict, escalation_id: int, note_text: str) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
            if not existing:
                raise EscalationNotFoundError()
            assert_event_access(admin, int(existing['event_id']))

            note = RequestRoutingModel.create_internal_note(
                conn,
                entity_type='ESCALATION',
                entity_id=escalation_id,
                author_admin_id=admin['id'],
                note_text=note_text,
            )
            RequestRoutingModel.record_activity_history(
                conn,
                entity_type='ESCALATION',
                entity_id=escalation_id,
                actor_admin_id=admin['id'],
                action='NOTE_ADDED',
                previous_value=None,
                new_value=note_text[:180],
            )
            return {'note': _format_internal_note(note)}
    except (EscalationNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error adding escalation note error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc


def get_escalation_history(db_params: dict, admin: dict, escalation_id: int) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        existing = RequestRoutingModel.get_escalation_by_id(conn, escalation_id)
        if not existing:
            raise EscalationNotFoundError()
        assert_event_access(admin, int(existing['event_id']))
        history = RequestRoutingModel.list_activity_history(conn, entity_type='ESCALATION', entity_id=escalation_id)
        return {'history': [_format_history_entry(h) for h in history]}
    except (EscalationNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error fetching escalation history error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def list_assignable_staff(db_params: dict, admin: dict, *, event_id: int | None = None) -> list[dict]:
    scoped_event_id = admin.get('assigned_event_id')
    effective_event_id = scoped_event_id if scoped_event_id is not None else event_id
    conn = None
    try:
        conn = get_db_connection(db_params)
        rows = AdminUserModel.list_staff_users(conn, event_id=effective_event_id)
        return [
            {
                'id': int(r['id']),
                'username': r['username'],
                'email': r['email'],
                'full_name': r['full_name'],
                'role': r['role'],
                'assigned_event_id': int(r['assigned_event_id']) if r.get('assigned_event_id') is not None else None,
            }
            for r in rows
        ]
    except pymysql.Error as exc:
        logger.error('Database error listing staff users error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def list_staff_alerts(db_params: dict, admin: dict, *, event_id: int | None = None, is_read: bool | None = None) -> dict:
    scoped_event_id = admin.get('assigned_event_id')
    if scoped_event_id is not None and event_id is not None:
        assert_event_access(admin, event_id)
    conn = None
    try:
        conn = get_db_connection(db_params)
        rows = RequestRoutingModel.list_internal_alerts(
            conn,
            scoped_event_id=scoped_event_id,
            event_id=event_id,
            is_read=is_read,
        )
        agg = RequestRoutingModel.get_routing_aggregates(conn, scoped_event_id=scoped_event_id)
        return {
            'alerts': [_format_internal_alert(r) for r in rows],
            'unread_count': agg['unread_alerts'],
        }
    except pymysql.Error as exc:
        logger.error('Database error listing staff alerts error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def mark_staff_alert_read(db_params: dict, admin: dict, alert_id: int) -> dict:
    try:
        with db_transaction(db_params) as conn:
            alert = RequestRoutingModel.get_internal_alert_by_id(conn, alert_id)
            if not alert:
                raise RequestNotFoundError('The requested internal alert was not found.')
            assert_event_access(admin, int(alert['event_id']))
            RequestRoutingModel.mark_internal_alert_read(conn, alert_id)
            updated = RequestRoutingModel.get_internal_alert_by_id(conn, alert_id)
            return {'alert': _format_internal_alert(updated)}
    except (RequestNotFoundError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error marking alert read error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
