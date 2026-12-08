from app.db import get_db_connection


def _login_as_test_admin(client):
    resp = client.post(
        '/api/admin/auth/login',
        json={'email': 'admin.test@example.com', 'password': 'TestAdminPass#2026'},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    return body['data']['csrf_token']


# --- A. Authentication & Authorization Tests (1-6) ---

def test_admin_login_valid_and_invalid_credentials(client):
    bad = client.post(
        '/api/admin/auth/login',
        json={'email': 'admin.test@example.com', 'password': 'WrongPassword!'},
    )
    assert bad.status_code == 401
    assert bad.get_json()['error']['code'] == 'INVALID_CREDENTIALS'

    ok = client.post(
        '/api/admin/auth/login',
        json={'email': '  ADMIN.TEST@example.com ', 'password': 'TestAdminPass#2026'},
    )
    assert ok.status_code == 200
    body = ok.get_json()
    assert body['success'] is True
    assert body['data']['admin']['email'] == 'admin.test@example.com'
    assert body['data']['admin']['role'] == 'SUPER_ADMIN'
    assert body['data']['csrf_token']
    assert 'eventflow_admin_session=' in (ok.headers.get('Set-Cookie') or '')
    assert 'HttpOnly' in (ok.headers.get('Set-Cookie') or '')


def test_unauthenticated_access_rejected_across_protected_endpoints(client):
    for path in (
        '/api/admin/auth/me',
        '/api/admin/dashboard/summary',
        '/api/admin/attendees',
        '/api/admin/attendees/1',
        '/api/admin/requests',
    ):
        resp = client.get(path)
        assert resp.status_code == 401
        assert resp.get_json()['error']['code'] == 'AUTH_REQUIRED'


def test_logout_revokes_session_and_rejects_subsequent_protected_requests(client):
    csrf = _login_as_test_admin(client)

    me_before = client.get('/api/admin/auth/me')
    assert me_before.status_code == 200

    # Logout without CSRF fails with 403
    bad_logout = client.post('/api/admin/auth/logout')
    assert bad_logout.status_code == 403
    assert bad_logout.get_json()['error']['code'] == 'CSRF_INVALID'

    # Valid logout revokes session
    logout_resp = client.post('/api/admin/auth/logout', headers={'X-CSRF-Token': csrf})
    assert logout_resp.status_code == 200

    # Subsequent access rejected
    me_after = client.get('/api/admin/auth/me')
    assert me_after.status_code == 401
    dash_after = client.get('/api/admin/dashboard/summary')
    assert dash_after.status_code == 401


def test_expired_or_tampered_session_cookie_rejected(client, db_params):
    _login_as_test_admin(client)

    # Expire all sessions in DB
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('UPDATE admin_sessions SET expires_at = DATE_SUB(UTC_TIMESTAMP(), INTERVAL 5 MINUTE)')
        conn.commit()
    finally:
        conn.close()

    resp = client.get('/api/admin/attendees')
    assert resp.status_code == 401
    assert resp.get_json()['error']['code'] == 'INVALID_SESSION'


# --- B. Dashboard Tests (7-12) ---

def test_dashboard_summary_empty_and_populated_counts(client, db_params):
    _login_as_test_admin(client)

    # Empty attendee state: 4 events exist (total non-cancelled capacity = 5 + 5 + 1 + 10 = 21)
    empty_resp = client.get('/api/admin/dashboard/summary')
    assert empty_resp.status_code == 200
    empty_summary = empty_resp.get_json()['data']['summary']
    assert empty_summary['total_registrations'] == 0
    assert empty_summary['total_capacity'] == 21
    assert empty_summary['available_seats'] == 21
    assert empty_summary['total_events'] == 4
    assert empty_summary['pending_special_requests'] == 0

    # Register two attendees + insert one PENDING special_request
    r1 = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Priya Menon', 'email': 'priya@example.com'},
    )
    assert r1.status_code == 201
    r2 = client.post(
        '/api/registrations',
        json={'event_id': 3, 'full_name': 'Kabir Roy', 'email': 'kabir@example.com'},
    )
    assert r2.status_code == 201

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO special_requests (event_id, request_type, description, source_channel, priority, status)
                VALUES (1, 'ACCESSIBILITY', 'Ramp access needed', 'REGISTRATION_FORM', 'HIGH', 'PENDING')
                """
            )
        conn.commit()
    finally:
        conn.close()

    pop_resp = client.get('/api/admin/dashboard/summary')
    assert pop_resp.status_code == 200
    pop_data = pop_resp.get_json()['data']
    assert pop_data['summary']['total_registrations'] == 2
    assert pop_data['summary']['total_capacity'] == 21
    assert pop_data['summary']['available_seats'] == 19
    assert pop_data['summary']['pending_special_requests'] == 1
    assert len(pop_data['recent_registrations']) == 2
    assert len(pop_data['registration_trends']) >= 1


# --- C. Attendee Management, Search, Filtering, Pagination, Details (13-21) ---

def test_attendee_search_filter_pagination_and_details(client, db_params):
    _login_as_test_admin(client)

    reg_a = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Rahul Sharma',
            'email': 'rahul.sharma@example.com',
            'organization': 'ABC Engineering',
            'accommodation_notes': 'Wheelchair ramp access needed.',
        },
    )
    assert reg_a.status_code == 201
    code_a = reg_a.get_json()['data']['registration_code']

    client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Ananya Verma',
            'email': 'ananya.verma@example.com',
        },
    )
    client.post(
        '/api/registrations',
        json={
            'event_id': 2,
            'full_name': 'Dev Patel',
            'email': 'dev.patel@example.com',
        },
    )

    # List all + verify sensitive notes are NOT exposed in the list endpoint
    all_resp = client.get('/api/admin/attendees?page=1&limit=2')
    assert all_resp.status_code == 200
    all_data = all_resp.get_json()['data']
    assert all_data['pagination']['total_items'] == 3
    assert all_data['pagination']['total_pages'] == 2
    assert len(all_data['items']) == 2
    for row in all_data['items']:
        assert 'notes_submitted' not in row
        assert 'special_requirements' not in row

    page2 = client.get('/api/admin/attendees?page=2&limit=2')
    assert len(page2.get_json()['data']['items']) == 1

    # Search by name, email, registration code
    by_name = client.get('/api/admin/attendees?search=Rahul').get_json()['data']['items']
    assert len(by_name) == 1
    assert by_name[0]['full_name'] == 'Rahul Sharma'

    by_email = client.get('/api/admin/attendees?search=ananya.verma').get_json()['data']['items']
    assert len(by_email) == 1
    assert by_email[0]['email'] == 'ananya.verma@example.com'

    by_code = client.get(f'/api/admin/attendees?search={code_a}').get_json()['data']['items']
    assert len(by_code) == 1
    assert by_code[0]['registration_code'] == code_a

    # Filter by event & status
    ev2 = client.get('/api/admin/attendees?event_id=2&status=confirmed').get_json()['data']['items']
    assert len(ev2) == 1
    assert ev2[0]['full_name'] == 'Dev Patel'

    # Individual attendee detail view exposes special requirements ONLY to authenticated admin
    rahul_id = by_name[0]['id']
    detail = client.get(f'/api/admin/attendees/{rahul_id}')
    assert detail.status_code == 200
    detail_data = detail.get_json()['data']
    assert detail_data['special_requirements'] == 'Wheelchair ramp access needed.'
    assert detail_data['registration_code'] == code_a


# --- D & E. Privacy & End-to-End Public-to-Admin Integration (22-30) ---

def test_public_endpoints_never_expose_attendee_records_and_public_registration_still_works(client):
    # Public registration succeeds independently without admin login
    pub_reg = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Sneha Kulkarni',
            'email': 'sneha.k@example.com',
            'accommodation_notes': 'Private medical seating note',
        },
    )
    assert pub_reg.status_code == 201
    reg_code = pub_reg.get_json()['data']['registration_code']

    # Public event-info contains no attendee PII
    ev_info = client.get('/api/event-info?event_id=1').get_json()
    assert 'attendees' not in ev_info['data']
    assert ev_info['data']['event']['seats_remaining'] == 4

    # Public cannot access admin list or detail by registration/attendee ID
    assert client.get('/api/admin/attendees').status_code == 401
    assert client.get('/api/admin/attendees/1').status_code == 401
    assert client.get('/api/admin/requests').status_code == 401

    # Admin logs in and sees the newly registered attendee and updated counts
    _login_as_test_admin(client)
    summary = client.get('/api/admin/dashboard/summary').get_json()['data']['summary']
    assert summary['total_registrations'] == 1
    assert summary['available_seats'] == 20

    search_res = client.get(f'/api/admin/attendees?search={reg_code}').get_json()['data']['items']
    assert len(search_res) == 1
    assert search_res[0]['email'] == 'sneha.k@example.com'
