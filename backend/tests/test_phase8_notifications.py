from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app.db import db_transaction, get_db_connection
from app.models.admin_user import AdminUserModel
from app.models.notification_outbox import NotificationOutboxModel
from app.services.email_service import (
    EmailDeliveryError,
    EmailDeliveryResult,
    TestAdapterEmailProvider,
    send_email_via_provider,
)
from app.services.email_template_service import render_email_template
from app.services.notification_service import (
    dispatch_notification_by_id,
    notify_registration_confirmed,
    process_due_notifications,
)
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


def test_registration_acknowledgement_success_duplicate_and_failed_validation(app, client, db_params):
    TestAdapterEmailProvider.sent_messages.clear()
    app.config['MAIL_PARAMS'] = {
        **app.config['MAIL_PARAMS'],
        'provider': 'test_adapter',
        'from_address': 'organizer@eventflow.local',
        'async_dispatch': False,
    }

    # Invalid registration produces ZERO notifications
    bad_res = client.post('/api/registrations', json={'event_id': 1, 'full_name': '', 'email': 'bad'})
    assert bad_res.status_code == 400
    assert len(TestAdapterEmailProvider.sent_messages) == 0

    # Successful registration sends confirmation with real DB event details
    ok_res = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Rahul Sharma',
            'email': 'Rahul.Sharma@example.com',
            'ticket_type': 'GENERAL',
        },
    )
    assert ok_res.status_code == 201
    reg_code = ok_res.get_json()['data']['registration_code']

    assert len(TestAdapterEmailProvider.sent_messages) == 1
    sent = TestAdapterEmailProvider.sent_messages[0]
    assert sent['subject'] == 'Your Registration is Confirmed – Test AI Symposium'
    assert 'Rahul Sharma' in sent['text_body']
    assert reg_code in sent['text_body']
    assert 'Test Auditorium A' in sent['text_body']
    assert 'organizer@eventflow.local' in sent['text_body']

    # Duplicate registration rejected & creates NO extra notification
    dup_res = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Rahul Sharma',
            'email': 'rahul.sharma@example.com',
            'ticket_type': 'GENERAL',
        },
    )
    assert dup_res.status_code == 409
    assert len(TestAdapterEmailProvider.sent_messages) == 1

    # Capacity-full rejection on event 3 (capacity 1) creates confirmation only for 1st registrant
    res_seat1 = client.post(
        '/api/registrations',
        json={'event_id': 3, 'full_name': 'First Seat', 'email': 'first@example.com', 'ticket_type': 'GENERAL'},
    )
    assert res_seat1.status_code == 201
    res_seat2 = client.post(
        '/api/registrations',
        json={'event_id': 3, 'full_name': 'Second Seat', 'email': 'second@example.com', 'ticket_type': 'GENERAL'},
    )
    assert res_seat2.status_code == 409
    assert len(TestAdapterEmailProvider.sent_messages) == 2


def test_registration_succeeds_even_when_email_provider_fails(app, client, db_params):
    app.config['MAIL_PARAMS'] = {
        **app.config['MAIL_PARAMS'],
        'provider': 'smtp',
        'host': '127.0.0.1',
        'port': 59999,
        'password': 'super-secret-smtp-password',
        'async_dispatch': False,
    }

    with patch(
        'app.services.notification_service.send_email_via_provider',
        side_effect=EmailDeliveryError(
            error_code='SMTP_CONNECTION_ERROR',
            safe_message='Temporary network/SMTP connection error (TimeoutError).',
            is_transient=True,
            provider_name='smtp',
        ),
    ):
        res = client.post(
            '/api/registrations',
            json={
                'event_id': 1,
                'full_name': 'Meera Nair',
                'email': 'meera@example.com',
                'ticket_type': 'GENERAL',
            },
        )
    assert res.status_code == 201
    assert res.get_json()['data']['registration_status'] == 'CONFIRMED'

    _login_admin(client)
    notif_res = client.get('/api/admin/notifications')
    assert notif_res.status_code == 200
    items = notif_res.get_json()['data']['notifications']
    assert len(items) == 1
    assert items[0]['delivery_status'] == 'retry_scheduled'
    assert items[0]['last_error_code'] == 'SMTP_CONNECTION_ERROR'
    assert 'super-secret-smtp-password' not in str(notif_res.get_json())


def test_special_request_ack_staff_alerts_assignment_reassignment_status_and_escalation(
    app, client, db_params
):
    TestAdapterEmailProvider.sent_messages.clear()
    app.config['MAIL_PARAMS'] = {
        **app.config['MAIL_PARAMS'],
        'provider': 'test_adapter',
        'from_address': 'noreply@eventflow.local',
        'async_dispatch': False,
    }

    staff_ev1 = _create_staff_user(
        db_params,
        username='staff_ev1',
        email='staff.ev1@example.com',
        full_name='Event 1 Accessibility Staff',
        role='EVENT_STAFF',
        assigned_event_id=1,
    )
    staff_ev2 = _create_staff_user(
        db_params,
        username='staff_ev2',
        email='staff.ev2@example.com',
        full_name='Event 2 Staff Only',
        role='EVENT_STAFF',
        assigned_event_id=2,
    )
    coord_2 = _create_staff_user(
        db_params,
        username='coord_2',
        email='coord2@example.com',
        full_name='Backup Coordinator',
        role='COORDINATOR',
        assigned_event_id=None,
    )

    mock_extraction = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'wheelchair_access',
                    'description': 'Needs ramp seating',
                    'evidence_text': 'wheelchair ramp',
                    'confidence_band': 'high',
                }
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
                'full_name': 'Ananya Rao',
                'email': 'ananya@example.com',
                'ticket_type': 'GENERAL',
                'special_requirements': 'I need wheelchair ramp access for my mobility condition.',
            },
        )
    assert reg_res.status_code == 201

    # Verify emails sent:
    # 1. REGISTRATION_ACK to ananya@example.com
    # 2. SPECIAL_REQUEST_RECEIVED to ananya@example.com (NO approval claim, NO sensitive medical details)
    # 3. STAFF_REQUEST_ALERT ONLY to staff.ev1@example.com (NEVER to staff.ev2@example.com)
    recipients_and_subjects = [(m['to_email'], m['subject'], m['text_body']) for m in TestAdapterEmailProvider.sent_messages]
    ack_msgs = [m for m in recipients_and_subjects if 'We Have Received Your Special Request' in m[1]]
    assert len(ack_msgs) == 1
    assert 'does not guarantee automatic approval' in ack_msgs[0][2]
    assert 'mobility condition' not in ack_msgs[0][1].lower()
    assert 'mobility condition' not in ack_msgs[0][2].lower()

    staff_alerts = [m for m in recipients_and_subjects if 'New Special Request' in m[1]]
    assert len(staff_alerts) == 1
    assert staff_alerts[0][0] == 'staff.ev1@example.com'
    assert all(m[0] != 'staff.ev2@example.com' for m in staff_alerts)

    # Assignment & Reassignment notify assigned staff member
    csrf, _ = _login_admin(client)
    reqs = client.get('/api/admin/requests').get_json()['data']['requests']
    req_id = reqs[0]['id']

    assert client.patch(
        f'/api/admin/requests/{req_id}/assign',
        json={'assigned_staff_id': staff_ev1['id']},
        headers={'X-CSRF-Token': csrf},
    ).status_code == 200
    assert any(
        m['to_email'] == 'staff.ev1@example.com' and 'Assigned REQ-' in m['subject']
        for m in TestAdapterEmailProvider.sent_messages
    )

    assert client.patch(
        f'/api/admin/requests/{req_id}/assign',
        json={'assigned_staff_id': coord_2['id']},
        headers={'X-CSRF-Token': csrf},
    ).status_code == 200
    assert any(
        m['to_email'] == 'coord2@example.com' and 'Assigned REQ-' in m['subject']
        for m in TestAdapterEmailProvider.sent_messages
    )

    # Add sensitive internal staff note, then update status -> RESOLVED
    secret_staff_note = 'INTERNAL ONLY: Staff coordinated rear gate escort.'
    assert client.post(
        f'/api/admin/requests/{req_id}/notes',
        json={'note_text': secret_staff_note},
        headers={'X-CSRF-Token': csrf},
    ).status_code == 201

    assert client.patch(
        f'/api/admin/requests/{req_id}/status',
        json={'status': 'RESOLVED', 'notes': 'INTERNAL NOTE DO NOT SHARE'},
        headers={'X-CSRF-Token': csrf},
    ).status_code == 200

    status_updates = [
        m for m in TestAdapterEmailProvider.sent_messages if 'Special Request Update' in m['subject']
    ]
    assert len(status_updates) == 1
    assert status_updates[0]['to_email'] == 'ananya@example.com'
    assert 'Request resolved' in status_updates[0]['text_body']
    assert 'INTERNAL ONLY' not in status_updates[0]['text_body']
    assert 'INTERNAL NOTE DO NOT SHARE' not in status_updates[0]['text_body']

    # Escalation created notifies coordinator(s)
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
        'answer': 'Not covered in approved FAQs.',
        'answer_status': 'unanswered',
        'requires_escalation': True,
        'sources': [],
    }
    with (
        patch('app.services.question_classification_service.generate_structured_json', return_value=cls_other),
        patch('app.services.faq_assistant_service.generate_structured_json', return_value=unanswered_ai),
    ):
        assert client.post(
            '/api/assistant/message',
            json={'event_id': 1, 'message': 'Is overnight equipment storage insured?', 'session_id': 'sess-esc-888'},
        ).status_code == 200

    assert any(
        'Unanswered Question Escalated' in m['subject'] and m['to_email'] in ('admin.test@example.com', 'coord2@example.com')
        for m in TestAdapterEmailProvider.sent_messages
    )


def test_retry_limits_permanent_vs_transient_restart_recovery_and_concurrency(app, client, db_params):
    mail_params = {
        'provider': 'smtp',
        'host': '127.0.0.1',
        'port': 1025,
        'from_address': 'noreply@eventflow.local',
        'max_retries': 2,
        'async_dispatch': False,
    }

    with db_transaction(db_params) as conn:
        row, created = NotificationOutboxModel.enqueue_idempotent(
            conn,
            event_id=1,
            attendee_id=None,
            request_id=None,
            escalation_id=None,
            recipient_email='worker@example.com',
            notification_type='REGISTRATION_ACK',
            subject='Your Registration is Confirmed – Test AI Symposium',
            template_name='registration_confirmation',
            payload_summary={
                'attendee_name': 'Worker Test',
                'event_title': 'Test AI Symposium',
                'registration_code': 'REG-CONC-1',
                'registration_status': 'CONFIRMED',
                'event_date_display': 'December 20, 2026',
                'event_time_display': '9:30 AM – 5:00 PM (Asia/Kolkata)',
                'venue_name': 'Test Auditorium A',
            },
            idempotency_key='CONC-KEY-1',
            max_retries=2,
        )
        # Duplicate enqueue rejected safely
        dup_row, dup_created = NotificationOutboxModel.enqueue_idempotent(
            conn,
            event_id=1,
            attendee_id=None,
            request_id=None,
            escalation_id=None,
            recipient_email='worker@example.com',
            notification_type='REGISTRATION_ACK',
            subject='Duplicate',
            template_name='registration_confirmation',
            payload_summary={},
            idempotency_key='CONC-KEY-1',
            max_retries=2,
        )
        assert created is True
        assert dup_created is False
        assert dup_row['id'] == row['id']
        notif_id = int(row['id'])

    # Transient failure -> retry_scheduled (attempt 1 of 2), then exhausted -> failed (attempt 2 of 2)
    with patch(
        'app.services.notification_service.send_email_via_provider',
        side_effect=EmailDeliveryError(
            error_code='SMTP_ERROR_421',
            safe_message='Transient busy response',
            is_transient=True,
            provider_name='smtp',
        ),
    ):
        res1 = dispatch_notification_by_id(db_params, mail_params, notif_id)
        assert res1['delivery_status'] == 'retry_scheduled'
        assert res1['retry_count'] == 1

        # Simulate next_retry_at due & restart recovery via process_due_notifications
        with db_transaction(db_params) as conn:
            with conn.cursor() as cur:
                cur.execute('UPDATE notification_logs SET next_retry_at = DATE_SUB(UTC_TIMESTAMP(), INTERVAL 5 SECOND) WHERE id = %s', (notif_id,))
        processed = process_due_notifications(db_params, mail_params)
        assert len(processed) == 1
        assert processed[0]['delivery_status'] == 'failed'
        assert processed[0]['retry_count'] == 2

    # Permanent error never marks retry_scheduled
    with db_transaction(db_params) as conn:
        perm_row, _ = NotificationOutboxModel.enqueue_idempotent(
            conn,
            event_id=1,
            attendee_id=None,
            request_id=None,
            escalation_id=None,
            recipient_email='bounce@example.com',
            notification_type='REGISTRATION_ACK',
            subject='Permanent Bounce Test',
            template_name='registration_confirmation',
            payload_summary={
                'attendee_name': 'Bounce',
                'event_title': 'Test AI Symposium',
                'registration_code': 'REG-PERM-1',
                'registration_status': 'CONFIRMED',
                'event_date_display': 'TBD',
                'event_time_display': 'TBD',
                'venue_name': 'TBD',
            },
            idempotency_key='PERM-KEY-1',
            max_retries=3,
        )
        perm_id = int(perm_row['id'])

    with patch(
        'app.services.notification_service.send_email_via_provider',
        side_effect=EmailDeliveryError(
            error_code='SMTP_ERROR_550',
            safe_message='Mailbox unavailable',
            is_transient=False,
            provider_name='smtp',
        ),
    ):
        perm_res = dispatch_notification_by_id(db_params, mail_params, perm_id)
        assert perm_res['delivery_status'] == 'failed'

    # Concurrent workers on the same pending notification only invoke provider ONCE
    with db_transaction(db_params) as conn:
        conc_row, _ = NotificationOutboxModel.enqueue_idempotent(
            conn,
            event_id=1,
            attendee_id=None,
            request_id=None,
            escalation_id=None,
            recipient_email='race@example.com',
            notification_type='REGISTRATION_ACK',
            subject='Concurrency Safe Test',
            template_name='registration_confirmation',
            payload_summary={
                'attendee_name': 'Race Test',
                'event_title': 'Test AI Symposium',
                'registration_code': 'REG-RACE-1',
                'registration_status': 'CONFIRMED',
                'event_date_display': 'December 20, 2026',
                'event_time_display': '9:30 AM',
                'venue_name': 'Hall A',
            },
            idempotency_key='RACE-KEY-1',
            max_retries=3,
        )
        conc_id = int(conc_row['id'])

    send_calls = []

    def fake_send(*args, **kwargs):
        send_calls.append(1)
        return EmailDeliveryResult(provider_name='smtp', provider_message_id='<msg-once@local>')

    with patch('app.services.notification_service.send_email_via_provider', side_effect=fake_send):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: dispatch_notification_by_id(db_params, mail_params, conc_id), range(4)))

    assert len(send_calls) == 1


def test_admin_monitoring_manual_retry_privacy_escaping_and_header_injection(app, client, db_params):
    # Unauthenticated access rejected
    assert client.get('/api/admin/notifications').status_code == 401
    assert client.get('/api/admin/notifications/summary').status_code == 401

    # HTML escaping & header injection prevention
    txt, html = render_email_template(
        'registration_confirmation',
        {
            'attendee_name': '<script>alert(1)</script>',
            'event_title': 'Summit & Expo',
            'registration_code': 'REG-XSS-1',
            'registration_status': 'CONFIRMED',
            'event_date_display': 'Dec 20, 2026',
            'event_time_display': '10:00 AM',
            'venue_name': 'Main Hall',
        },
    )
    assert '<script>alert(1)</script>' not in html
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in html

    try:
        send_email_via_provider(
            {'provider': 'test_adapter'},
            to_email='victim@example.com\r\nBcc: attacker@evil.com',
            subject='Test',
            text_body='Hi',
            html_body='<p>Hi</p>',
        )
        assert False, 'Expected header injection to be blocked'
    except EmailDeliveryError as exc:
        assert exc.error_code == 'HEADER_INJECTION_BLOCKED'

    # Create failed notification (max_retries=3, retry_count=1 -> eligible for manual retry)
    with db_transaction(db_params) as conn:
        fail_row, _ = NotificationOutboxModel.enqueue_idempotent(
            conn,
            event_id=1,
            attendee_id=None,
            request_id=None,
            escalation_id=None,
            recipient_email='manual.retry@example.com',
            notification_type='REGISTRATION_ACK',
            subject='Retry Test',
            template_name='registration_confirmation',
            payload_summary={
                'attendee_name': 'Retry User',
                'event_title': 'Test AI Symposium',
                'registration_code': 'REG-RETRY-1',
                'registration_status': 'CONFIRMED',
                'event_date_display': 'Dec 20, 2026',
                'event_time_display': '10:00 AM',
                'venue_name': 'Main Hall',
            },
            idempotency_key='MANUAL-RETRY-1',
            max_retries=3,
        )
        nid = int(fail_row['id'])
        NotificationOutboxModel.mark_delivery_failure(
            conn,
            nid,
            provider_name='smtp',
            error_code='SMTP_AUTH_FAILED',
            error_message='SMTP authentication failed.',
            is_transient=False,
            current_retry_count=0,
            max_retries=3,
            attempt_number=1,
        )

    csrf, _ = _login_admin(client)
    list_res = client.get('/api/admin/notifications?delivery_status=failed&page=1&limit=10')
    assert list_res.status_code == 200
    payload = list_res.get_json()['data']
    assert payload['pagination']['total'] == 1
    assert payload['notifications'][0]['recipient_masked'] == 'ma***@example.com'
    assert 'manual.retry@example.com' not in str(payload)

    # Manual retry with test_adapter configured succeeds and blocks second retry (409 already sent)
    app.config['MAIL_PARAMS'] = {**app.config['MAIL_PARAMS'], 'provider': 'test_adapter', 'async_dispatch': False}
    retry_res = client.post(
        f'/api/admin/notifications/{nid}/retry',
        headers={'X-CSRF-Token': csrf},
    )
    assert retry_res.status_code == 200
    assert retry_res.get_json()['data']['notification']['delivery_status'] == 'sent'
    assert len(retry_res.get_json()['data']['attempts']) == 2

    second_retry = client.post(
        f'/api/admin/notifications/{nid}/retry',
        headers={'X-CSRF-Token': csrf},
    )
    assert second_retry.status_code == 409
    assert second_retry.get_json()['error']['code'] == 'NOTIFICATION_RETRY_NOT_ALLOWED'
