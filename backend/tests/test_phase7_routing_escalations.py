from unittest.mock import patch
from app.db import db_transaction, get_db_connection
from app.models.admin_user import AdminUserModel
from app.models.faq_entry import FaqEntryModel
from app.utils.auth import hash_password


def _login_admin(client, email='admin.test@example.com', password='TestAdminPass#2026'):
    res = client.post('/api/admin/auth/login', json={'email': email, 'password': password})
    assert res.status_code == 200
    body = res.get_json()
    return body['data']['csrf_token'], body['data']['admin']


def _create_staff_user(db_params, *, username, email, full_name, role='EVENT_STAFF', assigned_event_id=None):
    with db_transaction(db_params) as conn:
        return AdminUserModel.upsert_admin_user(
            conn,
            username=username,
            email=email,
            full_name=full_name,
            password_hash=hash_password('StaffPass#2026'),
            role=role,
            assigned_event_id=assigned_event_id,
        )


def test_registration_special_requirements_creates_routed_requests_alerts_and_history(
    client, db_params
):

    mock_extraction = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'wheelchair_access',
                    'description': 'Needs ramp seating',
                    'evidence_text': 'wheelchair ramp seating',
                    'confidence_band': 'high',
                },
                {
                    'category': 'dietary_accommodation',
                    'description': 'Requires vegan meal option',
                    'evidence_text': 'vegan meal',
                    'confidence_band': 'medium',
                },
            ],
            'ambiguity_detected': False,
        },
        'clarification_needed': False,
        'human_review_recommended': True,
    }

    with patch('app.services.requirement_extraction_service.generate_structured_json', return_value=mock_extraction):
        reg_res = client.post(
            '/api/registrations',
            json={
                'event_id': 1,
                'full_name': 'Priya Nair',
                'email': 'priya.nair@example.com',
                'ticket_type': 'GENERAL',
                'special_requirements': 'I require wheelchair ramp seating and a vegan meal please.',
            },
        )

    assert reg_res.status_code == 201
    reg_body = reg_res.get_json()
    assert 'internal_notes' not in reg_body['data']

    csrf, _ = _login_admin(client)
    list_res = client.get('/api/admin/requests')
    assert list_res.status_code == 200
    items = list_res.get_json()['data']['requests']
    assert len(items) == 2

    types = {item['request_type'] for item in items}
    assert types == {'ACCESSIBILITY', 'DIETARY'}
    for item in items:
        assert item['status'] == 'UNASSIGNED'
        assert item['original_request_text'] == 'I require wheelchair ramp seating and a vegan meal please.'
        assert item['request_reference'].startswith('REQ-')

    # Verify alerts + audit history exist in MySQL and retry analysis is idempotent
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) AS c FROM staff_internal_alerts')
            assert cur.fetchone()['c'] == 2
            cur.execute('SELECT COUNT(*) AS c FROM request_activity_history WHERE action = "CREATED"')
            assert cur.fetchone()['c'] == 2
            cur.execute('SELECT id FROM requirement_analyses LIMIT 1')
            analysis_id = cur.fetchone()['id']
    finally:
        conn.close()

    with patch('app.services.requirement_extraction_service.generate_structured_json', return_value=mock_extraction):
        retry_res = client.post(
            f'/api/admin/analyses/{analysis_id}/retry',
            headers={'X-CSRF-Token': csrf},
        )
    assert retry_res.status_code == 200
    assert client.get('/api/admin/requests').get_json()['data']['pagination']['total'] == 2


def test_registration_no_requirement_creates_zero_special_requests(client):
    res = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Arjun Mehta',
            'email': 'arjun.mehta@example.com',
            'ticket_type': 'GENERAL',
            'special_requirements': 'No special requirements',
        },
    )
    assert res.status_code == 201
    _login_admin(client)
    list_res = client.get('/api/admin/requests')
    assert list_res.status_code == 200
    assert list_res.get_json()['data']['pagination']['total'] == 0


def test_failed_extraction_does_not_create_request_and_retry_recovers(client, db_params):

    with patch(
        'app.services.requirement_extraction_service.generate_structured_json',
        return_value={'unexpected': 'malformed'},
    ):
        reg_res = client.post(
            '/api/registrations',
            json={
                'event_id': 1,
                'full_name': 'Kiran Rao',
                'email': 'kiran.rao@example.com',
                'ticket_type': 'GENERAL',
                'special_requirements': 'Need sign language interpretation for keynote.',
            },
        )
    assert reg_res.status_code == 201

    csrf, _ = _login_admin(client)
    assert client.get('/api/admin/requests').get_json()['data']['pagination']['total'] == 0

    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id, analysis_status FROM requirement_analyses LIMIT 1')
            row = cur.fetchone()
            assert row['analysis_status'] == 'FAILED'
            analysis_id = row['id']
    finally:
        conn.close()

    recovered_output = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'communication_support',
                    'description': 'Needs sign language interpretation',
                    'evidence_text': 'sign language interpretation',
                    'confidence_band': 'high',
                }
            ],
            'ambiguity_detected': False,
        },
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    with patch('app.services.requirement_extraction_service.generate_structured_json', return_value=recovered_output):
        retry_res = client.post(
            f'/api/admin/analyses/{analysis_id}/retry',
            headers={'X-CSRF-Token': csrf},
        )
    assert retry_res.status_code == 200
    assert retry_res.get_json()['data']['analysis_status'] == 'COMPLETED'
    reqs = client.get('/api/admin/requests').get_json()['data']['requests']
    assert len(reqs) == 1
    assert reqs[0]['request_type'] == 'LANGUAGE'


def test_faq_unanswered_escalation_idempotency_and_invalid_llm_rejection(client, db_params):

    with db_transaction(db_params) as conn:
        FaqEntryModel.create_faq(
            conn,
            event_id=1,
            category='venue',
            question='Where is the auditorium?',
            answer='Building A, Main Hall.',
            keywords='venue,location,auditorium',
            is_approved=True,
            is_active=True,
            display_order=1,
            approved_by=None,
        )

    # 1. Answered FAQ does not create escalation
    cls_faq = {
        'primary_intent': 'event_faq',
        'secondary_intents': [],
        'classification': {'category': 'event_faq', 'confidence_band': 'high'},
        'faq_query': 'Where is the auditorium?',
        'clarification_needed': False,
        'human_review_recommended': False,
    }
    faq_ans = {
        'intent': 'event_faq',
        'answer': 'The auditorium is in Building A, Main Hall.',
        'answer_status': 'answered',
        'requires_escalation': False,
        'sources': [],  # will be injected from DB id dynamically below
    }
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM faq_entries WHERE event_id = 1 LIMIT 1')
            faq_id = int(cur.fetchone()['id'])
    finally:
        conn.close()
    faq_ans['sources'] = [{'faq_id': faq_id}]

    with (
        patch('app.services.question_classification_service.generate_structured_json', return_value=cls_faq),
        patch('app.services.faq_assistant_service.generate_structured_json', return_value=faq_ans),
    ):
        ans_res = client.post(
            '/api/assistant/message',
            json={'event_id': 1, 'message': 'Where is the auditorium?', 'session_id': 'sess-ok-1234'},
        )
    assert ans_res.status_code == 200
    assert ans_res.get_json()['data']['answer_status'] == 'answered'

    # 2. Malformed LLM output does NOT create trusted escalation
    with (
        patch('app.services.question_classification_service.generate_structured_json', return_value=cls_faq),
        patch('app.services.faq_assistant_service.generate_structured_json', return_value='NOT_JSON_DICT'),
    ):
        bad_res = client.post(
            '/api/assistant/message',
            json={'event_id': 1, 'message': 'Where is the auditorium parking pass?', 'session_id': 'sess-bad-1234'},
        )
    assert bad_res.status_code == 200
    assert bad_res.get_json()['data']['requires_escalation'] is True

    _login_admin(client)
    assert client.get('/api/admin/escalations').get_json()['data']['pagination']['total'] == 0

    # 3. Valid unanswered question creates single idempotent escalation + alert
    cls_other = {
        'primary_intent': 'other_event_question',
        'secondary_intents': [],
        'classification': {'category': 'other_event_question', 'confidence_band': 'high'},
        'faq_query': '',
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    unanswered_ai = {
        'intent': 'event_faq',
        'answer': 'This is not covered in the approved FAQs.',
        'answer_status': 'unanswered',
        'requires_escalation': True,
        'sources': [],
    }
    for _ in range(2):
        with (
            patch('app.services.question_classification_service.generate_structured_json', return_value=cls_other),
            patch('app.services.faq_assistant_service.generate_structured_json', return_value=unanswered_ai),
        ):
            esc_res = client.post(
                '/api/assistant/message',
                json={'event_id': 1, 'message': 'Can my sponsor ship a booth banner early?', 'session_id': 'sess-esc-1234'},
            )
            assert esc_res.status_code == 200
            assert esc_res.get_json()['data']['requires_escalation'] is True

    esc_list = client.get('/api/admin/escalations').get_json()['data']['escalations']
    assert len(esc_list) == 1
    assert esc_list[0]['escalation_reference'].startswith('ESC-')
    assert esc_list[0]['status'] == 'PENDING_ASSIGNMENT'


def test_assignment_status_transitions_notes_audit_history_and_rbac(client, db_params):

    staff_ev1 = _create_staff_user(
        db_params,
        username='staff_ev1',
        email='staff1@example.com',
        full_name='Event 1 Staff',
        role='EVENT_STAFF',
        assigned_event_id=1,
    )
    staff_ev2 = _create_staff_user(
        db_params,
        username='staff_ev2',
        email='staff2@example.com',
        full_name='Event 2 Staff',
        role='EVENT_STAFF',
        assigned_event_id=2,
    )

    extraction = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'mobility_assistance',
                    'description': 'Needs elevator escort',
                    'evidence_text': 'elevator escort',
                    'confidence_band': 'high',
                }
            ],
            'ambiguity_detected': False,
        },
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    with patch('app.services.requirement_extraction_service.generate_structured_json', return_value=extraction):
        client.post(
            '/api/registrations',
            json={
                'event_id': 1,
                'full_name': 'Neha Kapoor',
                'email': 'neha@example.com',
                'ticket_type': 'GENERAL',
                'special_requirements': 'I will need an elevator escort on arrival.',
            },
        )
        client.post(
            '/api/registrations',
            json={
                'event_id': 2,
                'full_name': 'Vikram Sen',
                'email': 'vikram@example.com',
                'ticket_type': 'GENERAL',
                'special_requirements': 'I will need an elevator escort at Hall B.',
            },
        )

    # Unauthenticated check
    assert client.get('/api/admin/requests').status_code == 401

    csrf_coord, _ = _login_admin(client)
    reqs = client.get('/api/admin/requests').get_json()['data']['requests']
    req_ev1 = next(r for r in reqs if r['event_id'] == 1)
    req_ev2 = next(r for r in reqs if r['event_id'] == 2)

    # Cross-event staff assignment rejected
    cross_res = client.patch(
        f"/api/admin/requests/{req_ev1['id']}/assign",
        json={'assigned_staff_id': staff_ev2['id']},
        headers={'X-CSRF-Token': csrf_coord},
    )
    assert cross_res.status_code == 400

    # Valid assignment moves UNASSIGNED -> ASSIGNED
    assign_res = client.patch(
        f"/api/admin/requests/{req_ev1['id']}/assign",
        json={'assigned_staff_id': staff_ev1['id']},
        headers={'X-CSRF-Token': csrf_coord},
    )
    assert assign_res.status_code == 200
    assert assign_res.get_json()['data']['request']['status'] == 'ASSIGNED'

    # Staff login scoped to event 1
    csrf_staff, _ = _login_admin(client, email='staff1@example.com', password='StaffPass#2026')
    staff_list = client.get('/api/admin/requests').get_json()['data']['requests']
    assert all(r['event_id'] == 1 for r in staff_list)

    # EVENT_STAFF blocked from event 2 detail, assign, and escalations
    assert client.get(f"/api/admin/requests/{req_ev2['id']}").status_code == 403
    assert client.patch(
        f"/api/admin/requests/{req_ev1['id']}/assign",
        json={'assigned_staff_id': staff_ev1['id']},
        headers={'X-CSRF-Token': csrf_staff},
    ).status_code == 403
    assert client.get('/api/admin/escalations').status_code == 403

    # EVENT_STAFF can update status & add internal note for event 1
    assert client.patch(
        f"/api/admin/requests/{req_ev1['id']}/status",
        json={'status': 'IN_PROGRESS', 'notes': 'Confirmed elevator access schedule'},
        headers={'X-CSRF-Token': csrf_staff},
    ).status_code == 200

    assert client.post(
        f"/api/admin/requests/{req_ev1['id']}/notes",
        json={'note_text': 'Escort volunteer assigned at Gate 2.'},
        headers={'X-CSRF-Token': csrf_staff},
    ).status_code == 201

    assert client.patch(
        f"/api/admin/requests/{req_ev1['id']}/status",
        json={'status': 'RESOLVED'},
        headers={'X-CSRF-Token': csrf_staff},
    ).status_code == 200

    # Invalid backward status transition RESOLVED -> UNASSIGNED rejected with 409
    bad_trans = client.patch(
        f"/api/admin/requests/{req_ev1['id']}/status",
        json={'status': 'UNASSIGNED'},
        headers={'X-CSRF-Token': csrf_staff},
    )
    assert bad_trans.status_code == 409
    assert bad_trans.get_json()['error']['code'] == 'INVALID_STATUS_TRANSITION'

    # Verify history & notes persisted and public registration endpoint does not leak them
    detail = client.get(f"/api/admin/requests/{req_ev1['id']}").get_json()['data']
    assert len(detail['internal_notes']) == 2
    actions = [h['action'] for h in detail['activity_history']]
    assert 'CREATED' in actions
    assert 'ASSIGNED' in actions
    assert 'STATUS_CHANGED' in actions
    assert 'NOTE_ADDED' in actions

    # Mark alert read
    alerts = client.get('/api/admin/alerts').get_json()['data']['alerts']
    assert len(alerts) >= 1
    assert client.patch(
        f"/api/admin/alerts/{alerts[0]['id']}/read",
        headers={'X-CSRF-Token': csrf_staff},
    ).status_code == 200


def test_escalation_lifecycle_notes_history_and_dashboard_metrics(client, db_params):
    cls_other = {
        'primary_intent': 'other_event_question',
        'secondary_intents': [],
        'classification': {'category': 'other_event_question', 'confidence_band': 'high'},
        'faq_query': '',
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    unanswered_ai = {
        'intent': 'event_faq',
        'answer': 'Not covered in FAQs.',
        'answer_status': 'unanswered',
        'requires_escalation': True,
        'sources': [],
    }
    with (
        patch('app.services.question_classification_service.generate_structured_json', return_value=cls_other),
        patch('app.services.faq_assistant_service.generate_structured_json', return_value=unanswered_ai),
    ):
        chat_res = client.post(
            '/api/assistant/message',
            json={
                'event_id': 1,
                'message': 'Can my team request an official VAT invoice for 5 tickets?',
                'session_id': 'sess-invoice-1',
            },
        )
    assert chat_res.status_code == 200
    assert 'internal_notes' not in chat_res.get_json()['data']

    csrf, admin = _login_admin(client)
    esc_list = client.get('/api/admin/escalations').get_json()['data']['escalations']
    assert len(esc_list) == 1
    esc_id = esc_list[0]['id']

    # Assign -> ASSIGNED
    res_assign = client.patch(
        f'/api/admin/escalations/{esc_id}/assign',
        json={'assigned_staff_id': admin['id']},
        headers={'X-CSRF-Token': csrf},
    )
    assert res_assign.status_code == 200
    assert res_assign.get_json()['data']['escalation']['status'] == 'ASSIGNED'

    # Transition ASSIGNED -> IN_PROGRESS -> ANSWERED -> RESOLVED
    for next_st in ('IN_PROGRESS', 'ANSWERED', 'RESOLVED'):
        res_st = client.patch(
            f'/api/admin/escalations/{esc_id}/status',
            json={'status': next_st, 'notes': f'Moved to {next_st}'},
            headers={'X-CSRF-Token': csrf},
        )
        assert res_st.status_code == 200
        assert res_st.get_json()['data']['escalation']['status'] == next_st

    # Invalid RESOLVED -> UNANSWERED blocked
    bad_esc = client.patch(
        f'/api/admin/escalations/{esc_id}/status',
        json={'status': 'UNANSWERED'},
        headers={'X-CSRF-Token': csrf},
    )
    assert bad_esc.status_code == 409

    # Add note + check history
    assert client.post(
        f'/api/admin/escalations/{esc_id}/notes',
        json={'note_text': 'Sent billing policy clarification draft.'},
        headers={'X-CSRF-Token': csrf},
    ).status_code == 201

    hist = client.get(f'/api/admin/escalations/{esc_id}/history').get_json()['data']['history']
    assert any(h['action'] == 'ASSIGNED' for h in hist)
    assert any(h['action'] == 'STATUS_CHANGED' and h['new_value'] == 'RESOLVED' for h in hist)

    dash = client.get('/api/admin/dashboard/summary').get_json()['data']['summary']
    assert dash['total_escalations'] == 1
    assert dash['resolved_escalations'] == 1
    assert dash['open_escalations'] == 0


def test_ai_chat_accommodation_routing_and_request_filters(client):
    cls_acc = {
        'primary_intent': 'special_accommodation_request',
        'secondary_intents': [],
        'classification': {'category': 'special_accommodation_request', 'confidence_band': 'high'},
        'faq_query': '',
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    ext_acc = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'hearing_accessibility',
                    'description': 'Needs assistive listening captions',
                    'evidence_text': 'live captions',
                    'confidence_band': 'high',
                }
            ],
            'ambiguity_detected': False,
        },
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    with (
        patch('app.services.question_classification_service.generate_structured_json', return_value=cls_acc),
        patch('app.services.requirement_extraction_service.generate_structured_json', return_value=ext_acc),
    ):
        res = client.post(
            '/api/assistant/message',
            json={
                'event_id': 1,
                'message': 'I will need live captions for the main stage.',
                'session_id': 'sess-acc-77',
            },
        )
    assert res.status_code == 200
    assert 'staff review' in res.get_json()['data']['answer'].lower()

    _login_admin(client)
    filtered = client.get(
        '/api/admin/requests?status=UNASSIGNED&request_type=VISUAL_HEARING&priority=HIGH&assigned_staff_id=unassigned&search=captions'
    ).get_json()['data']['requests']
    assert len(filtered) == 1
    assert filtered[0]['source_channel'] == 'AI_CHAT'
    assert filtered[0]['status'] == 'UNASSIGNED'
