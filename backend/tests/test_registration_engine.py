import threading
from concurrent.futures import ThreadPoolExecutor
import pymysql
import pytest
from app.db import get_db_connection
from app.models.event import EventModel
from app.schemas.registration_schema import validate_registration_payload
from app.services.registration_service import register_attendee


# --- Health & Event Info ---

def test_health_and_event_info_endpoints(client):
    health = client.get('/api/health')
    assert health.status_code == 200
    assert health.get_json() == {'status': 'ok', 'db': 'connected'}

    info = client.get('/api/event-info?event_id=1')
    assert info.status_code == 200
    body = info.get_json()
    assert body['success'] is True
    assert body['data']['event']['id'] == 1
    assert body['data']['event']['seats_remaining'] == 5
    assert body['data']['faqs'] == []


# --- A. Required Field Validation ---

def test_complete_valid_registration_persists_in_mysql(client, db_params):
    resp = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Rahul Sharma',
            'email': 'Rahul.Sharma@Example.com',
            'organization': 'ABC College',
            'phone': '+91-9876543210',
            'ticket_type': 'STUDENT',
            'accommodation_notes': 'Wheelchair accessibility required',
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data['success'] is True
    assert data['data']['registration_code'].startswith('REG-')
    assert data['data']['registration_status'] == 'CONFIRMED'
    assert data['data']['email'] == 'rahul.sharma@example.com'
    assert data['data']['special_request_recorded'] is True

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT * FROM attendees WHERE event_id = 1')
            rows = cur.fetchall()
            assert len(rows) == 1
            assert rows[0]['normalized_email'] == 'rahul.sharma@example.com'
            assert rows[0]['notes_submitted'] == 'Wheelchair accessibility required'
            cur.execute('SELECT confirmed_count FROM events WHERE id = 1')
            assert cur.fetchone()['confirmed_count'] == 1
    finally:
        conn.close()


@pytest.mark.parametrize(
    'payload, expected_field',
    [
        ({'event_id': 1, 'email': 'a@example.com'}, 'full_name'),
        ({'event_id': 1, 'full_name': 'Aarav'}, 'email'),
        ({'full_name': 'Aarav', 'email': 'a@example.com'}, 'event_id'),
        ({'event_id': 1, 'full_name': '', 'email': 'a@example.com'}, 'full_name'),
        ({'event_id': 1, 'full_name': '   ', 'email': 'a@example.com'}, 'full_name'),
        ({'event_id': 1, 'full_name': 'Aarav', 'email': '   '}, 'email'),
        ({'event_id': 1, 'full_name': 'Aarav', 'email': 'invalid-email'}, 'email'),
        ({'event_id': 1, 'full_name': 'Aarav', 'email': 'a@b'}, 'email'),
        ({'event_id': 'one', 'full_name': 'Aarav', 'email': 'a@example.com'}, 'event_id'),
        ({'event_id': True, 'full_name': 'Aarav', 'email': 'a@example.com'}, 'event_id'),
    ],
)
def test_required_and_format_validation_errors(client, payload, expected_field):
    resp = client.post('/api/registrations', json=payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert body['success'] is False
    assert body['error']['code'] == 'VALIDATION_ERROR'
    assert expected_field in body['error']['fields']


def test_malformed_and_non_object_request_bodies(client):
    bad_json = client.post(
        '/api/registrations',
        data='{not-valid-json',
        content_type='application/json',
    )
    assert bad_json.status_code == 400
    assert bad_json.get_json()['error']['code'] == 'INVALID_JSON'

    array_json = client.post('/api/registrations', json=[1, 2, 3])
    assert array_json.status_code == 400
    assert array_json.get_json()['error']['code'] == 'INVALID_JSON'


def test_mass_assignment_protection_rejects_unapproved_fields(client):
    resp = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Aarav Sharma',
            'email': 'aarav@example.com',
            'registration_status': 'CONFIRMED',
            'role': 'SUPER_ADMIN',
        },
    )
    assert resp.status_code == 400
    body = resp.get_json()
    assert body['error']['code'] == 'VALIDATION_ERROR'
    assert 'registration_status' in body['error']['fields']
    assert 'role' in body['error']['fields']


def test_optional_special_requirements_omitted_and_provided_and_aliases(client, db_params):
    r1 = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Meera Nair',
            'email': 'meera@example.com',
        },
    )
    assert r1.status_code == 201
    assert r1.get_json()['data']['special_request_recorded'] is False

    r2 = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Vikram Rao',
            'email': 'vikram@example.com',
            'college': 'XYZ Institute',
            'contact_number': '9876543210',
            'special_requirements': 'Vegetarian lunch',
        },
    )
    assert r2.status_code == 201
    assert r2.get_json()['data']['special_request_recorded'] is True

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT notes_submitted, organization, phone FROM attendees ORDER BY id ASC')
            rows = cur.fetchall()
            assert rows[0]['notes_submitted'] is None
            assert rows[1]['notes_submitted'] == 'Vegetarian lunch'
            assert rows[1]['organization'] == 'XYZ Institute'
            assert rows[1]['phone'] == '9876543210'
    finally:
        conn.close()


# --- B. Duplicate Registration ---

def test_duplicate_prevention_normalization_and_cross_event(client, db_params):
    first = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Rahul', 'email': 'Rahul@gmail.com'},
    )
    assert first.status_code == 201

    exact_dup = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Rahul', 'email': 'rahul@gmail.com'},
    )
    assert exact_dup.status_code == 409
    assert exact_dup.get_json()['error']['code'] == 'DUPLICATE_REGISTRATION'

    upper_dup = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Rahul', 'email': 'RAHUL@GMAIL.COM'},
    )
    assert upper_dup.status_code == 409
    assert upper_dup.get_json()['error']['code'] == 'DUPLICATE_REGISTRATION'

    spaced_dup = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Rahul', 'email': '   rahul@gmail.com  '},
    )
    assert spaced_dup.status_code == 409
    assert spaced_dup.get_json()['error']['code'] == 'DUPLICATE_REGISTRATION'

    different_event = client.post(
        '/api/registrations',
        json={'event_id': 2, 'full_name': 'Rahul', 'email': 'rahul@gmail.com'},
    )
    assert different_event.status_code == 201


# --- C. Event Capacity & Availability ---

def test_capacity_last_seat_full_zero_seats_nonexistent_and_closed(client, db_params):
    # Event 3 has max_capacity = 1, confirmed_count = 0
    last_seat = client.post(
        '/api/registrations',
        json={'event_id': 3, 'full_name': 'First Person', 'email': 'first@example.com'},
    )
    assert last_seat.status_code == 201

    full_attempt = client.post(
        '/api/registrations',
        json={'event_id': 3, 'full_name': 'Second Person', 'email': 'second@example.com'},
    )
    assert full_attempt.status_code == 409
    assert full_attempt.get_json()['error']['code'] == 'EVENT_CAPACITY_FULL'

    # Zero-seat remaining edge case even if status remained OPEN
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE events SET status = 'OPEN', confirmed_count = max_capacity WHERE id = 2")
        conn.commit()
    finally:
        conn.close()

    zero_seats = client.post(
        '/api/registrations',
        json={'event_id': 2, 'full_name': 'Late Person', 'email': 'late@example.com'},
    )
    assert zero_seats.status_code == 409
    assert zero_seats.get_json()['error']['code'] == 'EVENT_CAPACITY_FULL'

    nonexistent = client.post(
        '/api/registrations',
        json={'event_id': 9999, 'full_name': 'Ghost', 'email': 'ghost@example.com'},
    )
    assert nonexistent.status_code == 404
    assert nonexistent.get_json()['error']['code'] == 'EVENT_NOT_FOUND'

    closed = client.post(
        '/api/registrations',
        json={'event_id': 4, 'full_name': 'Closed Test', 'email': 'closed@example.com'},
    )
    assert closed.status_code == 409
    assert closed.get_json()['error']['code'] == 'REGISTRATION_CLOSED'


# --- D. Transaction Rollback & Real MySQL Concurrency ---

def test_concurrent_last_seat_registration_prevents_overbooking(db_params):
    """
    Two concurrent threads race for the single remaining seat on Event 3 (max_capacity=1).
    InnoDB SELECT ... FOR UPDATE must allow strictly 1 winner and reject the other.
    """
    barrier = threading.Barrier(2)

    def attempt(idx: int):
        validated = validate_registration_payload(
            {
                'event_id': 3,
                'full_name': f'Concurrent User {idx}',
                'email': f'concurrent{idx}@example.com',
            }
        )
        barrier.wait(timeout=5)
        try:
            res = register_attendee(db_params, validated)
            return ('OK', res['registration_code'])
        except Exception as exc:
            return ('ERR', getattr(exc, 'code', type(exc).__name__))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, [1, 2]))

    ok_outcomes = [o for o in outcomes if o[0] == 'OK']
    err_outcomes = [o for o in outcomes if o[0] == 'ERR']

    assert len(ok_outcomes) == 1
    assert len(err_outcomes) == 1
    assert err_outcomes[0][1] == 'EVENT_CAPACITY_FULL'

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT confirmed_count, status FROM events WHERE id = 3')
            ev = cur.fetchone()
            assert ev['confirmed_count'] == 1
            assert ev['status'] == 'FULL'
            cur.execute('SELECT COUNT(*) AS cnt FROM attendees WHERE event_id = 3')
            assert cur.fetchone()['cnt'] == 1
    finally:
        conn.close()


def test_concurrent_duplicate_email_submissions_create_single_record(db_params):
    barrier = threading.Barrier(2)

    def attempt(email_variant: str):
        validated = validate_registration_payload(
            {
                'event_id': 1,
                'full_name': 'Concurrent Duplicate',
                'email': email_variant,
            }
        )
        barrier.wait(timeout=5)
        try:
            res = register_attendee(db_params, validated)
            return ('OK', res['registration_code'])
        except Exception as exc:
            return ('ERR', getattr(exc, 'code', type(exc).__name__))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, ['Race@Example.com', '  race@example.com  ']))

    ok_outcomes = [o for o in outcomes if o[0] == 'OK']
    err_outcomes = [o for o in outcomes if o[0] == 'ERR']

    assert len(ok_outcomes) == 1
    assert len(err_outcomes) == 1
    assert err_outcomes[0][1] == 'DUPLICATE_REGISTRATION'

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) AS cnt FROM attendees WHERE event_id = 1')
            assert cur.fetchone()['cnt'] == 1
            cur.execute('SELECT confirmed_count FROM events WHERE id = 1')
            assert cur.fetchone()['confirmed_count'] == 1
    finally:
        conn.close()


def test_transaction_rolls_back_attendee_insert_when_counter_update_fails(
    client, db_params, monkeypatch
):
    def fail_increment(conn, event_id):
        raise pymysql.err.OperationalError(1205, 'Simulated DB update failure')

    monkeypatch.setattr(EventModel, 'increment_confirmed_count', fail_increment)

    resp = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Rollback Test User',
            'email': 'rollback@example.com',
        },
    )
    assert resp.status_code == 500
    body = resp.get_json()
    assert body['success'] is False
    assert body['error']['code'] == 'INTERNAL_ERROR'
    assert 'Simulated DB' not in body['error']['message']

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) AS cnt FROM attendees WHERE event_id = 1')
            assert cur.fetchone()['cnt'] == 0
            cur.execute('SELECT confirmed_count FROM events WHERE id = 1')
            assert cur.fetchone()['confirmed_count'] == 0
    finally:
        conn.close()
