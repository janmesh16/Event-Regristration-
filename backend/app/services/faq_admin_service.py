import pymysql
from app.db import db_transaction, get_db_connection
from app.models.event import EventModel
from app.models.faq_entry import FaqEntryModel
from app.utils.errors import DatabaseOperationError, EventNotFoundError, FaqNotFoundError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _serialize_faq(row: dict) -> dict:
    return {
        'id': int(row['id']),
        'event_id': int(row['event_id']),
        'event_title': row.get('event_title'),
        'category': row['category'],
        'question': row['question'],
        'answer': row['answer'],
        'keywords': row.get('keywords'),
        'is_approved': bool(row['is_approved']),
        'is_active': bool(row.get('is_active', True)),
        'approved_by': int(row['approved_by']) if row.get('approved_by') is not None else None,
        'approved_by_name': row.get('approved_by_name'),
        'display_order': int(row.get('display_order', 0)),
    }


def list_admin_faqs(
    db_params: dict,
    *,
    event_id: int | None = None,
    is_approved: bool | None = None,
    is_active: bool | None = None,
) -> dict:
    conn = None
    try:
        conn = get_db_connection(db_params)
        items = FaqEntryModel.list_admin_faqs(
            conn,
            event_id=event_id,
            is_approved=is_approved,
            is_active=is_active,
        )
        return {'items': [_serialize_faq(row) for row in items]}
    except pymysql.Error as exc:
        logger.error('Database error listing admin FAQs type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def create_admin_faq(db_params: dict, payload: dict, admin_user_id: int) -> dict:
    try:
        with db_transaction(db_params) as conn:
            event = EventModel.get_public_event(conn, event_id=payload['event_id'])
            if not event:
                raise EventNotFoundError(f"Event {payload['event_id']} does not exist.")

            created = FaqEntryModel.create_faq(
                conn,
                event_id=payload['event_id'],
                category=payload['category'],
                question=payload['question'],
                answer=payload['answer'],
                keywords=payload['keywords'],
                is_approved=payload['is_approved'],
                is_active=payload['is_active'],
                approved_by=admin_user_id if payload['is_approved'] else None,
                display_order=payload['display_order'],
            )
            logger.info('Admin created FAQ id=%s approved=%s', created['id'], payload['is_approved'])
            return _serialize_faq(created)
    except (EventNotFoundError, FaqNotFoundError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error creating FAQ type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc


def update_admin_faq(db_params: dict, faq_id: int, updates: dict, admin_user_id: int) -> dict:
    try:
        with db_transaction(db_params) as conn:
            existing = FaqEntryModel.get_by_id(conn, faq_id)
            if not existing:
                raise FaqNotFoundError()

            db_updates = dict(updates)
            if 'is_approved' in db_updates:
                db_updates['approved_by'] = admin_user_id if db_updates['is_approved'] else None
                db_updates['is_approved'] = 1 if db_updates['is_approved'] else 0
            if 'is_active' in db_updates:
                db_updates['is_active'] = 1 if db_updates['is_active'] else 0

            updated = FaqEntryModel.update_faq(conn, faq_id, db_updates)
            logger.info('Admin updated FAQ id=%s', faq_id)
            return _serialize_faq(updated)
    except FaqNotFoundError:
        raise
    except pymysql.Error as exc:
        logger.error('Database error updating FAQ id=%s type=%s', faq_id, type(exc).__name__)
        raise DatabaseOperationError() from exc
