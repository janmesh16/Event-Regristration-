from datetime import datetime, timezone
import pymysql
from app.db import db_transaction, get_db_connection
from app.models.attendee import AttendeeModel
from app.models.event import EventModel
from app.models.faq_entry import FaqEntryModel
from app.utils.errors import (
    DatabaseOperationError,
    DuplicateRegistrationError,
    EventCapacityFullError,
    EventNotFoundError,
    EventUnavailableError,
)
from app.utils.logging_utils import get_logger
from app.utils.validators import generate_registration_code

logger = get_logger(__name__)

MAX_CODE_GENERATION_ATTEMPTS = 3
MAX_DEADLOCK_RETRIES = 2


def _format_dt_iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.strftime('%Y-%m-%dT%H:%M:%S')
        return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return str(value)


def check_database_health(db_params: dict) -> bool:
    """Verify MySQL connectivity without mutating state."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        with conn.cursor() as cursor:
            cursor.execute('SELECT 1 AS ok')
            row = cursor.fetchone()
            return bool(row and row.get('ok') == 1)
    except pymysql.Error:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_public_event_info(db_params: dict, event_id: int | None = None) -> dict:
    """Retrieve public, non-PII event metadata and seat availability summary."""
    conn = None
    try:
        conn = get_db_connection(db_params)
        event = EventModel.get_public_event(conn, event_id=event_id)
        if not event:
            raise EventNotFoundError('No matching event was found.')

        max_capacity = int(event['max_capacity'])
        confirmed_count = int(event['confirmed_count'])
        seats_remaining = max(0, max_capacity - confirmed_count)

        approved_faqs = FaqEntryModel.list_public_approved_active(conn, int(event['id']))
        public_faqs = [
            {
                'id': int(faq['id']),
                'category': faq['category'],
                'question': faq['question'],
                'answer': faq['answer'],
            }
            for faq in approved_faqs
        ]

        return {
            'event': {
                'id': int(event['id']),
                'event_code': event['event_code'],
                'title': event['title'],
                'description': event['description'],
                'start_time': _format_dt_iso(event['start_time']),
                'end_time': _format_dt_iso(event['end_time']),
                'timezone': event['timezone'],
                'venue_name': event['venue_name'],
                'status': event['status'],
                'max_capacity': max_capacity,
                'seats_remaining': seats_remaining,
            },
            'faqs': public_faqs,
        }
    except EventNotFoundError:
        raise
    except pymysql.Error as exc:
        logger.error('Database error fetching event info error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def register_attendee(db_params: dict, validated: dict) -> dict:
    """
    Execute deterministic attendee registration inside an InnoDB ACID transaction:
    1. Lock target event row (`SELECT ... FOR UPDATE`).
    2. Verify event existence, OPEN status, and registration deadline.
    3. Verify duplicate prevention on `(event_id, normalized_email)`.
    4. Verify capacity using both locked counter and confirmed attendee count.
    5. Insert attendee with server-controlled `CONFIRMED` status.
    6. Atomically increment `events.confirmed_count` (marking `FULL` if reached).
    """
    event_id = validated['event_id']
    normalized_email = validated['normalized_email']

    for deadlock_attempt in range(MAX_DEADLOCK_RETRIES + 1):
        try:
            with db_transaction(db_params) as conn:
                event = EventModel.lock_event_for_registration(conn, event_id)
                if not event:
                    raise EventNotFoundError(f'Event {event_id} does not exist.')

                event_status = event['status']
                max_capacity = int(event['max_capacity'])
                confirmed_count = int(event['confirmed_count'])

                if event_status == 'FULL':
                    raise EventCapacityFullError()
                if event_status != 'OPEN':
                    raise EventUnavailableError(
                        'This event is currently not accepting registrations.'
                    )

                deadline = event.get('registration_deadline')
                db_now = event.get('db_now')
                if deadline is not None and db_now is not None and db_now > deadline:
                    raise EventUnavailableError('The registration deadline for this event has passed.')

                # Check duplicate registration inside the locked transaction
                if AttendeeModel.exists_by_event_and_email(conn, event_id, normalized_email):
                    raise DuplicateRegistrationError()

                # Enforce capacity against both atomic counter and actual confirmed rows
                confirmed_rows = AttendeeModel.count_confirmed_by_event(conn, event_id)
                if confirmed_count >= max_capacity or confirmed_rows >= max_capacity:
                    raise EventCapacityFullError()

                created_row = None
                for attempt in range(MAX_CODE_GENERATION_ATTEMPTS):
                    reg_code = generate_registration_code()
                    try:
                        created_row = AttendeeModel.insert_attendee(
                            conn,
                            event_id=event_id,
                            registration_code=reg_code,
                            full_name=validated['full_name'],
                            email=normalized_email,
                            normalized_email=normalized_email,
                            phone=validated['phone'],
                            organization=validated['organization'],
                            ticket_type=validated['ticket_type'],
                            notes_submitted=validated['notes_submitted'],
                        )
                        break
                    except pymysql.err.IntegrityError as exc:
                        mysql_err_code = exc.args[0] if exc.args else None
                        err_msg = str(exc.args[1]) if len(exc.args) > 1 else ''
                        if mysql_err_code == 1062 and 'uq_attendees_event_email' in err_msg:
                            raise DuplicateRegistrationError() from exc
                        if (
                            mysql_err_code == 1062
                            and 'uq_attendees_reg_code' in err_msg
                            and attempt < MAX_CODE_GENERATION_ATTEMPTS - 1
                        ):
                            continue
                        if mysql_err_code == 1062:
                            raise DuplicateRegistrationError() from exc
                        raise DatabaseOperationError() from exc

                if created_row is None:
                    raise DatabaseOperationError()

                updated = EventModel.increment_confirmed_count(conn, event_id)
                if not updated:
                    raise EventCapacityFullError()

                has_notes = bool(validated['notes_submitted'])
                logger.info(
                    'Registration confirmed event_id=%s reg_code=%s has_notes=%s',
                    event_id,
                    created_row['registration_code'],
                    has_notes,
                )

                return {
                    'registration_code': created_row['registration_code'],
                    'event_id': int(event['id']),
                    'event_title': event['title'],
                    'full_name': validated['full_name'],
                    'email': normalized_email,
                    'registration_status': created_row['registration_status'],
                    'special_request_recorded': has_notes,
                    'special_request_notice': (
                        'Your special requirements note has been saved with your registration for coordinator review in a later phase.'
                        if has_notes
                        else None
                    ),
                    'acknowledgement_status': 'STORED',
                    'registered_at': _format_dt_iso(created_row['registered_at']),
                }
        except (
            EventNotFoundError,
            DuplicateRegistrationError,
            EventCapacityFullError,
            EventUnavailableError,
            DatabaseOperationError,
        ):
            raise
        except pymysql.Error as exc:
            err_code = exc.args[0] if exc.args else None
            if err_code == 1213 and deadlock_attempt < MAX_DEADLOCK_RETRIES:
                logger.warning(
                    'Transient MySQL deadlock during registration event_id=%s retry=%s',
                    event_id,
                    deadlock_attempt + 1,
                )
                continue
            logger.error(
                'Database error during registration event_id=%s error_type=%s mysql_code=%s',
                event_id,
                type(exc).__name__,
                err_code,
            )
            raise DatabaseOperationError() from exc
