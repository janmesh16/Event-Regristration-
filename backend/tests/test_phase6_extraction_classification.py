import json
import httpx
import pytest
from app.db import get_db_connection
from app.services.question_classification_service import (
    classify_question,
    validate_classification_output,
)
from app.services.requirement_extraction_service import (
    extract_requirements,
    validate_extraction_output,
)


def _mock_gemini_json(payload: dict):
    class MockResponse:
        status_code = 200

        @staticmethod
        def json():
            return {
                'candidates': [
                    {'content': {'parts': [{'text': json.dumps(payload)}]}}
                ]
            }

    return MockResponse()


# --- A. Requirement Extraction (1-11) ---

@pytest.mark.parametrize(
    'message, category, evidence, description',
    [
        (
            'I require wheelchair accessibility at the venue.',
            'wheelchair_access',
            'I require wheelchair accessibility',
            'Wheelchair accessibility required at the venue.',
        ),
        (
            'I need help with entering and moving around the event venue.',
            'mobility_assistance',
            'help with entering and moving around',
            'Assistance needed entering and moving around the venue.',
        ),
        (
            'I have difficulty hearing announcements. Could there be some assistance?',
            'hearing_accessibility',
            'difficulty hearing announcements',
            'Assistance with hearing event announcements.',
        ),
        (
            'I need large-print visual handouts for the sessions.',
            'visual_accessibility',
            'large-print visual handouts',
            'Large-print visual handouts requested.',
        ),
        (
            'I would prefer vegetarian food.',
            'dietary_accommodation',
            'vegetarian food',
            'Vegetarian food preference.',
        ),
    ],
)
def test_extracts_explicit_requirement_categories_with_evidence(
    monkeypatch, message, category, evidence, description
):
    monkeypatch.setattr(
        httpx,
        'post',
        lambda *a, **kw: _mock_gemini_json(
            {
                'requirement_analysis': {
                    'requirement_detected': True,
                    'requirements': [
                        {
                            'category': category,
                            'description': description,
                            'evidence_text': evidence,
                            'confidence_band': 'high',
                        }
                    ],
                    'ambiguity_detected': False,
                },
                'clarification_needed': False,
                'human_review_recommended': True,
            }
        ),
    )

    res = extract_requirements({'provider': 'gemini', 'api_key': 'mock-key'}, message=message)
    assert res['valid'] is True
    assert res['analysis_status'] == 'COMPLETED'
    assert res['requirement_analysis']['requirement_detected'] is True
    req = res['requirement_analysis']['requirements'][0]
    assert req['category'] == category
    assert req['evidence_text'] == evidence


def test_no_special_requirements_shortcut_and_multiple_requirements(monkeypatch):
    # Deterministic no-requirement shortcut avoids LLM call
    called = {'count': 0}

    def fail_if_called(*a, **kw):
        called['count'] += 1
        raise AssertionError('LLM should not be called for explicit no-requirement text')

    monkeypatch.setattr(httpx, 'post', fail_if_called)
    none_res = extract_requirements(
        {'provider': 'gemini', 'api_key': 'mock-key'},
        message='No special requirements.',
    )
    assert called['count'] == 0
    assert none_res['requirement_analysis']['requirement_detected'] is False
    assert none_res['requirement_analysis']['requirements'] == []

    # Multiple requirements in one message
    multi_msg = 'I require wheelchair access and vegetarian food.'
    monkeypatch.setattr(
        httpx,
        'post',
        lambda *a, **kw: _mock_gemini_json(
            {
                'requirement_analysis': {
                    'requirement_detected': True,
                    'requirements': [
                        {
                            'category': 'wheelchair_access',
                            'description': 'Wheelchair access required.',
                            'evidence_text': 'wheelchair access',
                            'confidence_band': 'high',
                        },
                        {
                            'category': 'dietary_accommodation',
                            'description': 'Vegetarian food requested.',
                            'evidence_text': 'vegetarian food',
                            'confidence_band': 'high',
                        },
                    ],
                    'ambiguity_detected': False,
                },
                'clarification_needed': False,
                'human_review_recommended': True,
            }
        ),
    )
    multi_res = extract_requirements({'provider': 'gemini', 'api_key': 'mock-key'}, message=multi_msg)
    cats = [r['category'] for r in multi_res['requirement_analysis']['requirements']]
    assert cats == ['wheelchair_access', 'dietary_accommodation']


def test_rejects_hallucinated_evidence_and_handles_ambiguous_requirements():
    original = 'I use a wheelchair.'
    # Model tries to invent extra unmentioned assistance & medical diagnosis
    raw = {
        'requirement_analysis': {
            'requirement_detected': True,
            'requirements': [
                {
                    'category': 'wheelchair_access',
                    'description': 'Attendee uses a wheelchair.',
                    'evidence_text': 'I use a wheelchair',
                    'confidence_band': 'medium',
                },
                {
                    'category': 'dietary_accommodation',
                    'description': 'Invented gluten-free allergy.',
                    'evidence_text': 'celiac allergy',  # NOT in original message!
                    'confidence_band': 'high',
                },
            ],
            'ambiguity_detected': False,
        },
        'clarification_needed': False,
        'human_review_recommended': True,
    }
    validated = validate_extraction_output(raw, original)
    reqs = validated['requirement_analysis']['requirements']
    assert len(reqs) == 1
    assert reqs[0]['category'] == 'wheelchair_access'

    # Ambiguous low-confidence requirement flags clarification & human review
    ambig = validate_extraction_output(
        {
            'requirement_analysis': {
                'requirement_detected': True,
                'requirements': [
                    {
                        'category': 'unclear',
                        'description': 'Unspecified assistance requested.',
                        'evidence_text': 'need some help',
                        'confidence_band': 'low',
                    }
                ],
                'ambiguity_detected': True,
            },
            'clarification_needed': False,
            'human_review_recommended': False,
        },
        'I might need some help at the entrance.',
    )
    assert ambig['clarification_needed'] is True
    assert ambig['human_review_recommended'] is True


# --- B. Question Classification & Multi-Intent Distinction (12-19) ---

@pytest.mark.parametrize(
    'message, expected_cat, expected_secondary',
    [
        ('When is the event?', 'event_faq', []),
        ('How can I check my registration?', 'registration_support', []),
        ('Does the venue have wheelchair ramps?', 'accessibility_information', []),
        ('I require wheelchair assistance during the event.', 'special_accommodation_request', []),
        ('Tell me a joke unrelated to the event.', 'out_of_scope', []),
        ('Please help me.', 'unclear', []),
        (
            'Is wheelchair access available? I will also need assistance entering the venue.',
            'accessibility_information',
            ['special_accommodation_request'],
        ),
    ],
)
def test_question_classification_and_multi_intent_distinction(
    monkeypatch, message, expected_cat, expected_secondary
):
    monkeypatch.setattr(
        httpx,
        'post',
        lambda *a, **kw: _mock_gemini_json(
            {
                'primary_intent': expected_cat,
                'secondary_intents': expected_secondary,
                'classification': {
                    'category': expected_cat,
                    'confidence_band': 'low' if expected_cat == 'unclear' else 'high',
                },
                'faq_query': message if expected_cat in {'event_faq', 'accessibility_information', 'registration_support'} else None,
                'clarification_needed': expected_cat == 'unclear',
                'human_review_recommended': expected_cat in {'special_accommodation_request', 'unclear'},
            }
        ),
    )

    res = classify_question({'provider': 'gemini', 'api_key': 'mock-key'}, message=message)
    assert res['valid'] is True
    assert res['primary_intent'] == expected_cat
    assert res['secondary_intents'] == expected_secondary


def test_rejects_invalid_classification_category_and_malformed_json():
    bad_cat = validate_classification_output(
        {
            'primary_intent': 'invented_category',
            'secondary_intents': [],
            'classification': {'category': 'invented_category', 'confidence_band': 'high'},
            'faq_query': None,
            'clarification_needed': False,
            'human_review_recommended': False,
        }
    )
    assert bad_cat['valid'] is False
    assert bad_cat['primary_intent'] == 'unclear'
    assert bad_cat['clarification_needed'] is True

    malformed = validate_classification_output(None)
    assert malformed['valid'] is False
    assert malformed['human_review_recommended'] is True


# --- C. Chatbot Multi-Intent & Grounded FAQ Integration (20-23) ---

def test_chatbot_handles_combined_faq_and_accommodation_and_unclear_without_fabrication(
    app, client, db_params, monkeypatch
):
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO faq_entries (
                    id, event_id, category, question, answer, keywords,
                    is_approved, is_active, display_order
                ) VALUES (
                    3, 1, 'Venue', 'Where is the event venue?',
                    'Main Engineering Auditorium, Block C.',
                    'venue,location,where,auditorium', TRUE, TRUE, 1
                )
                """
            )
        conn.commit()
    finally:
        conn.close()

    app.config['AI_PARAMS'] = {**app.config['AI_PARAMS'], 'api_key': 'mock-key'}

    def fake_post(url, json=None, **kw):
        sys_txt = json['system_instruction']['parts'][0]['text']
        if 'Question Classifier' in sys_txt:
            return _mock_gemini_json(
                {
                    'primary_intent': 'event_faq',
                    'secondary_intents': ['special_accommodation_request'],
                    'classification': {'category': 'event_faq', 'confidence_band': 'high'},
                    'faq_query': 'Where is the event venue?',
                    'clarification_needed': False,
                    'human_review_recommended': True,
                }
            )
        if 'Requirement Extraction Assistant' in sys_txt:
            return _mock_gemini_json(
                {
                    'requirement_analysis': {
                        'requirement_detected': True,
                        'requirements': [
                            {
                                'category': 'wheelchair_access',
                                'description': 'Wheelchair assistance needed.',
                                'evidence_text': 'wheelchair assistance',
                                'confidence_band': 'high',
                            }
                        ],
                        'ambiguity_detected': False,
                    },
                    'clarification_needed': False,
                    'human_review_recommended': True,
                }
            )
        return _mock_gemini_json(
            {
                'intent': 'event_faq',
                'answer': 'The venue is Main Engineering Auditorium, Block C.',
                'answer_status': 'answered',
                'requires_escalation': False,
                'sources': [{'faq_id': 3, 'topic': 'Venue'}],
            }
        )

    monkeypatch.setattr(httpx, 'post', fake_post)

    combined = client.post(
        '/api/assistant/message',
        json={
            'event_id': 1,
            'message': 'Where is the venue, and I also need wheelchair assistance.',
        },
    )
    assert combined.status_code == 200
    cdata = combined.get_json()['data']
    assert 'Main Engineering Auditorium, Block C' in cdata['answer']
    assert 'cannot approve or forward' in cdata['answer']
    assert cdata['sources'] == [{'faq_id': 3, 'topic': 'Venue'}]
    # Internal extraction payload is NOT leaked to public response
    assert 'extracted_requirements' not in cdata
    assert 'evidence_text' not in json.dumps(cdata)

    # Verify stored internally in `requirement_analyses` for Phase 7
    conn = get_db_connection(db_params)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT * FROM requirement_analyses')
            rows = cur.fetchall()
            assert len(rows) == 1
            assert rows[0]['source_type'] == 'AI_CHAT'
            assert rows[0]['analysis_status'] == 'COMPLETED'
            assert 'wheelchair_access' in rows[0]['extracted_requirements']
    finally:
        conn.close()


# --- D & E. Registration Post-Commit Integration, Failure Resilience & Admin Auth (24-36) ---

def test_registration_succeeds_even_when_llm_unavailable_and_protects_analyses(
    app, client, db_params, monkeypatch
):
    # 24. Registration without special requirements makes zero LLM calls
    monkeypatch.setattr(httpx, 'post', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('No LLM expected')))
    r_no_notes = client.post(
        '/api/registrations',
        json={'event_id': 1, 'full_name': 'Kiran Rao', 'email': 'kiran@example.com'},
    )
    assert r_no_notes.status_code == 201

    # 26. Registration WITH special requirements STILL succeeds (201) when LLM key is missing/unavailable
    app.config['AI_PARAMS'] = {**app.config['AI_PARAMS'], 'api_key': ''}
    r_failed_ai = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Neha Kapoor',
            'email': 'neha@example.com',
            'accommodation_notes': 'I require wheelchair accessibility.',
        },
    )
    assert r_failed_ai.status_code == 201
    assert r_failed_ai.get_json()['data']['registration_status'] == 'CONFIRMED'

    # 25. Registration WITH special requirements and working LLM stores COMPLETED analysis post-commit
    app.config['AI_PARAMS'] = {**app.config['AI_PARAMS'], 'api_key': 'mock-key'}
    monkeypatch.setattr(
        httpx,
        'post',
        lambda *a, **kw: _mock_gemini_json(
            {
                'requirement_analysis': {
                    'requirement_detected': True,
                    'requirements': [
                        {
                            'category': 'hearing_accessibility',
                            'description': 'Needs captions or hearing assistance.',
                            'evidence_text': 'hearing assistance',
                            'confidence_band': 'high',
                        }
                    ],
                    'ambiguity_detected': False,
                },
                'clarification_needed': False,
                'human_review_recommended': True,
            }
        ),
    )
    r_ok_ai = client.post(
        '/api/registrations',
        json={
            'event_id': 1,
            'full_name': 'Arjun Mehta',
            'email': 'arjun@example.com',
            'accommodation_notes': 'I need hearing assistance at the auditorium.',
        },
    )
    assert r_ok_ai.status_code == 201

    # 36. Unauthenticated user cannot access internal requirement analyses
    assert client.get('/api/admin/analyses').status_code == 401

    # Authenticated admin sees both FAILED (retry-eligible) and COMPLETED analyses
    client.post(
        '/api/admin/auth/login',
        json={'email': 'admin.test@example.com', 'password': 'TestAdminPass#2026'},
    )
    admin_res = client.get('/api/admin/analyses')
    assert admin_res.status_code == 200
    items = admin_res.get_json()['data']['items']
    statuses = {item['analysis_status'] for item in items}
    assert 'FAILED' in statuses
    assert 'COMPLETED' in statuses
