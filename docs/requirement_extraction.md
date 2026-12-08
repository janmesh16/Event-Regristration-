# AI Requirement Extraction & Question Classification — Phase 6 Specification

**Project:** AI-Powered Event Registration Assistant (Case Study No. 167)  
**Scope:** Explicit Requirement Extraction, Multi-Intent Question Classification, Validation, and Post-Commit Registration Integration  

---

## 1. Requirement Extraction Architecture

Implemented in [requirement_extraction_service.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/services/requirement_extraction_service.py) using [requirement_extraction_prompt.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/prompts/requirement_extraction_prompt.py):
- Analyzes free-text special requirements from both `REGISTRATION_FORM` (`notes_submitted`) and `AI_CHAT` messages.
- Uses a deterministic fast-path (`_is_explicit_no_requirement`) for blank or explicit `"none"` / `"no special requirements"` submissions without invoking the LLM.
- Treats attendee input as untrusted text and extracts only explicitly communicated needs.

---

## 2. Question Classification Architecture

Implemented in [question_classification_service.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/services/question_classification_service.py) using [question_classification_prompt.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/prompts/question_classification_prompt.py):
- Runs as the intent-routing stage for `POST /api/assistant/message`.
- Supports single-intent and multi-intent messages (`primary_intent` + `secondary_intents`), plus an isolated `faq_query` for downstream grounded FAQ retrieval.
- Explicitly distinguishes informational accessibility inquiries (`accessibility_information`, e.g., *"Does the venue have wheelchair ramps?"*) from personal accommodation requests (`special_accommodation_request`, e.g., *"I require wheelchair assistance"*).

---

## 3. Extraction Categories (`EXTRACTION_CATEGORIES`)

- `wheelchair_access` — Wheelchair access, ramps, or wheelchair-accessible seating.
- `mobility_assistance` — Assistance entering, navigating, or moving around the venue.
- `visual_accessibility` — Large print, visual aids, or front-row visibility needs.
- `hearing_accessibility` — Captions, assistive listening, or audio clarity needs.
- `communication_support` — Sign language interpretation or communication support.
- `dietary_accommodation` — Dietary preferences or food allergy accommodations.
- `other_accommodation` — Other explicitly stated event accommodations.
- `none` — No special requirement stated.
- `unclear` — Ambiguous wording requiring attendee clarification.

---

## 4. Classification Categories (`CLASSIFICATION_CATEGORIES`)

- `event_faq` — Routine logistics, schedule, venue, certificate, or approved policy questions.
- `registration_support` — Registration process, ticket types, or confirmation questions.
- `accessibility_information` — Informational questions asking whether accessibility features exist.
- `special_accommodation_request` — Explicit personal accommodation or assistance requests.
- `other_event_question` — Event-specific questions outside standard FAQs or registration rules.
- `out_of_scope` — Queries unrelated to the event or registration.
- `unclear` — Vague or ambiguous messages needing clarification.

---

## 5. Prompt Engineering Approach

- Prompts reside exclusively in `backend/app/prompts/` separated from Flask routes and SQL logic.
- Both prompts enforce JSON-only output, forbid medical/disability inference, prohibit fabricating event facts, and isolate attendee input inside `<attendee_message>` delimiters to prevent prompt injection.

---

## 6. Structured JSON Contracts

- **Extraction Output:** `{"requirement_analysis": {"requirement_detected": bool, "requirements": [{"category", "description", "evidence_text", "confidence_band"}], "ambiguity_detected": bool}, "clarification_needed": bool, "human_review_recommended": bool}`
- **Classification Output:** `{"primary_intent": str, "secondary_intents": [str], "classification": {"category": str, "confidence_band": "high"|"medium"|"low"}, "faq_query": str|null, "clarification_needed": bool, "human_review_recommended": bool}`

---

## 7. Validation Rules

- **Evidence Substring Verification:** `validate_extraction_output()` verifies every extracted item's `evidence_text` is literally contained in the attendee's original message (whitespace-normalized, case-insensitive). Any invented item is rejected.
- **Enum & Type Enforcement:** Invalid categories, missing keys, invalid confidence bands (`high`/`medium`/`low`), or malformed JSON trigger safe fallback states (`FAILED` analysis or `unclear` classification with `human_review_recommended = True`).

---

## 8. Registration Form Integration

- In [registration_routes.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/routes/registration_routes.py), `register_attendee()` executes and **commits** the InnoDB `FOR UPDATE` registration transaction first.
- Only when `notes_submitted` is non-empty, `analyze_registration_notes_post_commit()` runs **after** transaction commit.
- If the LLM is unavailable or fails, `requirement_analyses` records `analysis_status = 'FAILED'` (eligible for retry) while the `201 Created` registration remains `CONFIRMED`.

---

## 9. Chatbot Integration

- In [faq_assistant_service.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/services/faq_assistant_service.py):
  - Informational intents (`event_faq`, `registration_support`, `accessibility_information`) invoke Phase 5's grounded FAQ retrieval & answering pipeline.
  - `special_accommodation_request` triggers `extract_requirements()`, persists internal `requirement_analyses`, and returns a non-promissory notice (never claiming approval or staff forwarding).
  - Multi-intent messages (e.g., FAQ + accommodation) answer the grounded FAQ AND capture the requirement safely.

---

## 10. Data Storage Strategy

- Added `requirement_analyses` table via [004_requirement_analyses.sql](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/database/migrations/004_requirement_analyses.sql) with foreign keys to `events(id)` and nullable `attendees(id)`, storing `PENDING` / `COMPLETED` / `FAILED` states for Phase 7 staff routing without duplicating attendee PII.

---

## 11. Privacy Considerations

- Public chatbot responses never expose `extracted_requirements`, `evidence_text`, or `human_review_recommended`.
- `GET /api/admin/analyses` is protected by `@require_admin()` (`HttpOnly` cookie session).
- Logs omit raw accommodation text, emails, and secrets.

---

## 12. Testing Methodology

- Automated unit and MySQL integration tests in [test_phase6_extraction_classification.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/tests/test_phase6_extraction_classification.py) verify all extraction categories, no-requirement shortcut, hallucinated evidence rejection, multi-intent classification, chatbot integration, registration post-commit resilience when LLM fails, and admin-only access to `/api/admin/analyses` using mocked `httpx.post` LLM responses and real MySQL `event_registration_test_db`.

---

## 13. Known Limitations

- Staff escalation records (`escalations`), special request approval/rejection (`special_requests`), and automated staff/attendee notifications are intentionally deferred to Phase 7.
- Live LLM provider verification requires setting `AI_API_KEY` in `backend/.env`.
- **Phase 7 Integration:** Once an extraction analysis commits with `analysis_status='COMPLETED'`, `route_special_requests_from_analysis` idempotently creates `special_requests` rows (`UNASSIGNED`/`PENDING_REVIEW`, never auto-approved), internal alerts (`staff_internal_alerts`), and audit history (`request_activity_history`). Admins can retry failed analyses via `POST /api/admin/analyses/<id>/retry`.
