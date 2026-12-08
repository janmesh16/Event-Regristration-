from datetime import date, datetime, timezone
import math
import pymysql
from app.db import get_db_connection
from app.models.admin_queries import AdminQueryModel
from app.utils.errors import AttendeeNotFoundError, DatabaseOperationError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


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


def get_dashboard_summary(db_params: dict, *, scoped_event_id: int | None = None) -> dict:
    """Retrieve database-backed metrics, event overview, recent registrations, and trends."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        agg = AdminQueryModel.get_dashboard_aggregates(conn, scoped_event_id=scoped_event_id)
        events = AdminQueryModel.get_events_overview(conn)
        recent = AdminQueryModel.get_recent_registrations(conn, limit=8)
        trends = AdminQueryModel.get_registration_trends(conn, days=14)

        formatted_events = [
            {
                'id': int(ev['id']),
                'event_code': ev['event_code'],
                'title': ev['title'],
                'start_time': _iso_str(ev['start_time']),
                'end_time': _iso_str(ev['end_time']),
                'timezone': ev['timezone'],
                'venue_name': ev['venue_name'],
                'max_capacity': int(ev['max_capacity']),
                'confirmed_count': int(ev['confirmed_count']),
                'available_seats': max(0, int(ev['max_capacity']) - int(ev['confirmed_count'])),
                'status': ev['status'],
            }
            for ev in events
        ]

        formatted_recent = [
            {
                'id': int(r['id']),
                'registration_code': r['registration_code'],
                'full_name': r['full_name'],
                'email': r['email'],
                'ticket_type': r['ticket_type'],
                'registration_status': r['registration_status'],
                'registered_at': _iso_str(r['registered_at']),
                'event_id': int(r['event_id']),
                'event_title': r['event_title'],
            }
            for r in recent
        ]

        formatted_trends = [
            {
                'date': _iso_str(t['reg_date']),
                'confirmed_count': int(t['confirmed_count']),
            }
            for t in trends
        ]

        return {
            'summary': agg,
            'events': formatted_events,
            'recent_registrations': formatted_recent,
            'registration_trends': formatted_trends,
        }
    except pymysql.Error as exc:
        logger.error('Database error fetching dashboard summary error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_attendees_list(db_params: dict, filters: dict) -> dict:
    """Retrieve paginated, searchable, filterable attendee records (excluding sensitive notes)."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        items, total_items = AdminQueryModel.list_attendees_paginated(
            conn,
            page=filters['page'],
            limit=filters['limit'],
            search=filters['search'],
            event_id=filters['event_id'],
            status=filters['status'],
            date_from=filters['date_from'],
            date_to=filters['date_to'],
        )
        events = AdminQueryModel.get_events_overview(conn)

        total_pages = max(1, math.ceil(total_items / filters['limit'])) if total_items > 0 else 0

        formatted_items = [
            {
                'id': int(row['id']),
                'registration_code': row['registration_code'],
                'event_id': int(row['event_id']),
                'event_title': row['event_title'],
                'full_name': row['full_name'],
                'email': row['email'],
                'organization': row['organization'],
                'phone': row['phone'],
                'ticket_type': row['ticket_type'],
                'registration_status': row['registration_status'],
                'has_special_requirements': bool(row['has_special_requirements']),
                'registered_at': _iso_str(row['registered_at']),
            }
            for row in items
        ]

        event_options = [
            {'id': int(ev['id']), 'title': ev['title'], 'event_code': ev['event_code']}
            for ev in events
        ]

        return {
            'items': formatted_items,
            'pagination': {
                'page': filters['page'],
                'limit': filters['limit'],
                'page_size': filters['limit'],
                'total_items': total_items,
                'total_pages': total_pages,
            },
            'event_options': event_options,
        }
    except pymysql.Error as exc:
        logger.error('Database error listing attendees error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_attendee_details(db_params: dict, attendee_id: int) -> dict:
    """Retrieve full authorized details for a single attendee including special requirements."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        row = AdminQueryModel.get_attendee_detail(conn, attendee_id)
        if not row:
            raise AttendeeNotFoundError()

        return {
            'id': int(row['id']),
            'registration_code': row['registration_code'],
            'event_id': int(row['event_id']),
            'event_code': row['event_code'],
            'event_title': row['event_title'],
            'event_start_time': _iso_str(row['event_start_time']),
            'event_venue_name': row['event_venue_name'],
            'full_name': row['full_name'],
            'email': row['email'],
            'organization': row['organization'],
            'phone': row['phone'],
            'ticket_type': row['ticket_type'],
            'registration_status': row['registration_status'],
            'special_requirements': row['notes_submitted'],
            'linked_special_requests': [
                {
                    'id': int(sr['id']),
                    'request_type': sr['request_type'],
                    'description': sr['description'],
                    'source_channel': sr['source_channel'],
                    'priority': sr['priority'],
                    'status': sr['status'],
                    'created_at': _iso_str(sr['created_at']),
                }
                for sr in row.get('linked_special_requests', [])
            ],
            'registered_at': _iso_str(row['registered_at']),
            'updated_at': _iso_str(row['updated_at']),
        }
    except AttendeeNotFoundError:
        raise
    except pymysql.Error as exc:
        logger.error(
            'Database error fetching attendee detail attendee_id=%s error_type=%s',
            attendee_id,
            type(exc).__name__,
        )
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_special_requests_list(db_params: dict, filters: dict) -> dict:
    """Retrieve paginated records from existing `special_requests` table."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        items, total_items = AdminQueryModel.list_special_requests_paginated(
            conn,
            page=filters['page'],
            limit=filters['limit'],
            event_id=filters['event_id'],
            status=filters['status'],
            request_type=filters['request_type'],
        )
        total_pages = max(1, math.ceil(total_items / filters['limit'])) if total_items > 0 else 0

        return {
            'items': [
                {
                    'id': int(sr['id']),
                    'event_id': int(sr['event_id']),
                    'event_title': sr['event_title'],
                    'attendee_id': int(sr['attendee_id']) if sr['attendee_id'] is not None else None,
                    'attendee_name': sr['attendee_name'],
                    'requester_email': sr['requester_email'],
                    'request_type': sr['request_type'],
                    'description': sr['description'],
                    'source_channel': sr['source_channel'],
                    'priority': sr['priority'],
                    'status': sr['status'],
                    'created_at': _iso_str(sr['created_at']),
                }
                for sr in items
            ],
            'pagination': {
                'page': filters['page'],
                'limit': filters['limit'],
                'page_size': filters['limit'],
                'total_items': total_items,
                'total_pages': total_pages,
            },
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
