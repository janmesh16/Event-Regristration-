import pytest
from app import create_app
from app.db import get_db_connection
from app.models.admin_user import AdminUserModel
from app.utils.auth import hash_password
from app.utils.rate_limiter import assistant_rate_limiter, notification_retry_rate_limiter
from config import TestingConfig


@pytest.fixture(scope='session')
def db_params():
    cfg = TestingConfig()
    return cfg.db_params()


@pytest.fixture(autouse=True)
def reset_test_database(db_params):
    """
    Cleanly isolate each test inside `event_registration_test_db` ONLY.
    Never modifies `event_registration_db`.
    """
    assert db_params['database'] == 'event_registration_test_db'
    assistant_rate_limiter.reset()
    notification_retry_rate_limiter.reset()
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cursor:
            cursor.execute('DELETE FROM notification_attempts')
            cursor.execute('DELETE FROM notification_logs')
            cursor.execute('DELETE FROM staff_internal_alerts')
            cursor.execute('DELETE FROM staff_internal_notes')
            cursor.execute('DELETE FROM request_activity_history')
            cursor.execute('DELETE FROM escalations')
            cursor.execute('DELETE FROM special_requests')
            cursor.execute('DELETE FROM requirement_analyses')
            cursor.execute('DELETE FROM assistant_turns')
            cursor.execute('DELETE FROM faq_entries')
            cursor.execute('DELETE FROM admin_sessions')
            cursor.execute('DELETE FROM attendees')
            cursor.execute('DELETE FROM admin_users')
            cursor.execute('DELETE FROM events')
            cursor.execute(
                """
                INSERT INTO events (
                    id, event_code, title, description, start_time, end_time,
                    timezone, venue_name, registration_deadline, max_capacity,
                    confirmed_count, status
                ) VALUES
                (
                    1, 'TEST-SYMP-1', 'Test AI Symposium',
                    'Primary test event with capacity 5.',
                    '2026-12-20 09:30:00', '2026-12-20 17:00:00',
                    'Asia/Kolkata', 'Test Auditorium A',
                    '2027-12-20 23:59:59', 5, 0, 'OPEN'
                ),
                (
                    2, 'TEST-SYMP-2', 'Second Open Event',
                    'Secondary test event for cross-event uniqueness.',
                    '2026-12-21 09:30:00', '2026-12-21 17:00:00',
                    'Asia/Kolkata', 'Test Auditorium B',
                    '2027-12-21 23:59:59', 5, 0, 'OPEN'
                ),
                (
                    3, 'TEST-LAST-SEAT', 'Last Seat Event',
                    'Event configured for last-seat capacity testing.',
                    '2026-12-22 09:30:00', '2026-12-22 17:00:00',
                    'Asia/Kolkata', 'Test Hall C',
                    '2027-12-22 23:59:59', 1, 0, 'OPEN'
                ),
                (
                    4, 'TEST-CLOSED', 'Closed Event',
                    'Event not accepting registrations.',
                    '2026-12-23 09:30:00', '2026-12-23 17:00:00',
                    'Asia/Kolkata', 'Test Hall D',
                    '2027-12-23 23:59:59', 10, 0, 'CLOSED'
                )
                """
            )
            AdminUserModel.upsert_admin_user(
                conn,
                username='test_admin',
                email='admin.test@example.com',
                full_name='Test Coordinator',
                password_hash=hash_password('TestAdminPass#2026'),
                role='SUPER_ADMIN',
            )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def app():
    return create_app('testing')


@pytest.fixture()
def client(app):
    return app.test_client()
