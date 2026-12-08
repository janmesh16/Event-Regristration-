# Case Study No. 167 Deliverables

Consolidation of the four required deliverables for **AI-Powered Event Registration Assistant (Case Study No. 167)**.

---

## Deliverable 1: Registration and FAQ Workflow
- **Architecture:** `RegistrationPage.jsx` loads live `GET /api/event-info` (event details, remaining seats, approved public FAQs), validates user inputs, presents a confirmation review step, submits `POST /api/registrations`, and embeds `ChatAssistant.jsx` (`POST /api/assistant/message`) for routine questions.
- **Deterministic Backend Validation (`registration_schema.py` & `registration_service.py`):** Enforces mandatory fields, email normalization, duplicate `(event_id, normalized_email)` rejection (`409`), and InnoDB `FOR UPDATE` capacity checks.
- **Grounded AI FAQ Execution (`faq_assistant_service.py`):** Retrieves top `5` approved, active FAQs for that `event_id`, validates cited `faq_id` sources, and triggers idempotent coordinator escalations when answers are unavailable.
- **Verification Evidence:** **PASSED** (`test_registration_engine.py`, `test_faq_assistant.py`, `test_phase9_system_verification.py`, `RegistrationPage.test.jsx`, `ChatAssistant.test.jsx`, live HTTP `200` on `127.0.0.1:5001`). *Note: LLM calls mocked cleanly because `AI_API_KEY` is absent in `backend/.env`.*

---

## Deliverable 2: Grounded FAQ Prompt and Registration Schema
- **Grounded FAQ System Prompt (`backend/app/prompts/faq_assistant_prompt.py`):**
  - Strictly binds answers to `<approved_faq_context>`, forbids inventing dates, venues, schedules, certificate policies, or accommodation approvals, requires exact integer `faq_id` citations in `sources`, sets `"answer_status": "unanswered"` & `"requires_escalation": true` when absent, and refuses attendee PII / prompt-override attempts.
- **FAQ Retrieval (`faq_retrieval_service.py`):** SQL-filtered (`is_approved = TRUE AND is_active = TRUE AND event_id = %s`) + synonym-expanded token scoring (`top_k = 5`).
- **Implemented Registration Schema (`database/schema.sql`):**
  - `events`: `id`, `event_code` (`UNIQUE`), `title`, `description`, `start_time`, `end_time`, `timezone`, `venue_name`, `registration_deadline`, `max_capacity` (`CHECK > 0`), `confirmed_count` (`CHECK <= max_capacity`), `status` (`DRAFT|OPEN|FULL|CLOSED|CANCELLED`).
  - `attendees`: `id`, `event_id` (`FK -> events.id`), `registration_code` (`UNIQUE`), `full_name`, `email`, `normalized_email`, `phone`, `organization`, `ticket_type` (`GENERAL|STUDENT|SPEAKER`), `registration_status` (`CONFIRMED|CANCELLED`), `notes_submitted`, `UNIQUE(event_id, normalized_email)`.
- **Verification Evidence:** **PASSED** (`test_mysql_schema_constraints_engines_and_fk_enforcement`, schema & prompt validation tests).

---

## Deliverable 3: Test Scenarios for Duplicates, Capacity and Special Requests
- **Duplicate Prevention Scenarios:** Exact duplicate email, uppercase/mixed-case email (`Rahul.Sharma@example.com` vs `rahul.sharma@example.com`), leading/trailing whitespace, concurrent duplicate submissions (`ThreadPoolExecutor`), and cross-event registration using the same email (`201` allowed).
- **Capacity & Concurrency Scenarios:** Open capacity, last-seat success + subsequent `409 EVENT_CAPACITY_FULL`, zero-remaining closed event rejection, concurrent 2-client 1-seat lock test (`[201, 409]`), and 20-request 10-thread concurrency stability with MySQL `1213` deadlock recovery (`20/20` `201`).
- **Special Request Routing Scenarios:** Multi-requirement registration (`wheelchair_access` + `dietary_accommodation`), AI chat accommodation extraction, explicit negative short-circuit (`"I do not have any special requirements."`), failed analysis recovery (`/api/admin/analyses/<id>/retry`), `UNASSIGNED` initial state (never auto-approved), assignment/reassignment, `409` invalid transitions, and audit history.
- **Verification Evidence:** **PASSED** (`test_registration_engine.py`, `test_phase7_routing_escalations.py`, `test_phase9_system_verification.py`).

---

## Deliverable 4: Privacy and Escalation Checklist
- **Attendee Data Privacy:** Public endpoints expose zero attendee lists or other registrants' PII; `faq_assistant_service.py` intercepts privacy/system-prompt probes pre-LLM (`out_of_scope`); `staff_internal_notes` are strictly excluded from public endpoints and attendee emails; recipient addresses are masked (`ma***@example.com`) in admin notification views.
- **Authorization & Scoping:** Argon2id password hashing, `HttpOnly` sessions, CSRF tokens, `SUPER_ADMIN`/`COORDINATOR` vs event-scoped `EVENT_STAFF` (`403 EVENT_SCOPE_FORBIDDEN` & `403 INSUFFICIENT_ROLE`).
- **Escalation & AI Validation:** Unanswered queries with `trusted_ai_output=True` create `escalations` (`ESC-*`) + coordinator alerts + `ESCALATION_CREATED` emails; malformed LLM responses fail safely without creating bogus escalations or auto-approving accommodations.
- **Documentation & Verification Evidence:** **PASSED** — documented in [docs/privacy_and_security_checklist.md](privacy_and_security_checklist.md) and verified by automated backend/frontend suites (`68` Pytest + `19` Vitest passing). *External LLM & live external SMTP delivery remain `NOT RUN` due to missing runtime provider credentials.*
