# Final System Architecture — AI-Powered Event Registration Assistant

**Case Study No. 167 – AI and Prompt Engineering**

---

## 1. Project Overview
`EventFlow` is a three-tier web platform separating deterministic event operations (registration validation, duplicate blocking, capacity locking, RBAC, audit trails, and transactional outbox tracking) from AI language processing (grounded FAQ Q&A, intent classification, and explicit accommodation extraction).

## 2. Frontend Architecture (`frontend/src/`)
- **Framework:** React `19` + Vite `6.0.11`, client-side history routing (`window.history.pushState`) in `App.jsx`.
- **Public View:** `RegistrationPage.jsx` integrates `EventInfo.jsx`, `RegistrationForm.jsx` (review step before submit, error banners, `RegistrationSuccess.jsx`), and `ChatAssistant.jsx` (session-scoped multi-turn drawer with starter FAQ questions). Optional isolated `registrationMockAdapter.js` runs strictly when Demo Mode is explicitly selected.
- **Protected Admin Portal (`/admin/*`):** `useAdminAuth` verifies `GET /api/admin/auth/me` using `HttpOnly` cookies and holds the `X-CSRF-Token` strictly in JS memory (`adminService.js`). Pages include `AdminLoginPage.jsx`, `AdminDashboardPage.jsx`, `AttendeeManagementPage.jsx`, `RequestsEscalationsPage.jsx`, `AdminNotificationsPage.jsx`, and `AdminFaqsPage.jsx`.

## 3. Backend Architecture (`backend/app/`)
- **Framework:** Python `3.14.3` + Flask `3.1.0` factory (`create_app`) with `Flask-Cors` (`supports_credentials=True`).
- **Layered Design:**
  - `routes/`: HTTP request parsing, blueprint routing (`registration_bp`, `assistant_bp`, `admin_bp`), `@require_admin` RBAC/CSRF checks, and sliding-window rate limits (`rate_limiter.py`).
  - `schemas/`: Strict payload validation, unknown-field rejection (mass-assignment protection), pagination/filter bounds.
  - `services/`: Deterministic transactions (`registration_service.py`), grounded AI orchestration (`faq_assistant_service.py`, `faq_retrieval_service.py`, `question_classification_service.py`, `requirement_extraction_service.py`, `llm_service.py`), routing & escalation (`request_routing_service.py`), admin queries/auth (`admin_auth_service.py`, `admin_service.py`, `faq_admin_service.py`), email & outbox (`email_service.py`, `email_template_service.py`, `notification_service.py`).
  - `models/`: Parameterized PyMySQL data access over `db.py` (`db_transaction` with automatic rollback on failure).

## 4. Database Architecture (`database/schema.sql`, `migrations/001..006`)
MySQL `InnoDB` database (`event_registration_db` / isolated `event_registration_test_db`) comprising **14** tables with `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, and `CHECK` constraints (documented in `docs/final_database_documentation.md`).

## 5. AI Service, Retrieval, Extraction & Classification Architecture
- **FAQ Retrieval (`faq_retrieval_service.py`):** Tokenizes user message + recent session turns, expands domain synonyms (`venue`/`auditorium`, `date`/`schedule`, `wheelchair`/`accessibility`, etc.), scores ONLY `is_approved = TRUE AND is_active = TRUE` rows for the requested `event_id`, and passes top `5` FAQs.
- **Question Classification (`question_classification_service.py`):** Classifies attendee messages into one of `7` closed labels plus `secondary_intents` and `faq_query`.
- **Requirement Extraction (`requirement_extraction_service.py`):** Short-circuits explicit "no requirement" phrases deterministically; otherwise prompts LLM for verbatim `evidence_text` quotes verified against the original attendee text, saving `requirement_analyses` post-commit without blocking registration.

## 6. Registration Validation, Request Routing & Notification Architecture
- **Registration (`registration_service.py`):** Locks `events` row (`FOR UPDATE`), verifies `OPEN` status & deadline, checks `(event_id, normalized_email)` uniqueness, verifies `confirmed_count < max_capacity`, inserts `attendees`, increments counter atomically, and retries MySQL transient deadlock `1213`.
- **Routing & Escalation (`request_routing_service.py`):** Converts `COMPLETED` extracted items into `special_requests` (`UNASSIGNED` / `PENDING_REVIEW`, never auto-approved) and validated unanswered queries (`trusted_ai_output=True`) into `escalations` (`PENDING_ASSIGNMENT`) with SHA-256 `idempotency_key` deduplication, internal alerts, `staff_internal_notes`, and `request_activity_history`.
- **Notifications (`notification_service.py`):** Post-commit transactional outbox (`notification_logs` + `notification_attempts`) rendered via Jinja2 autoescaped templates (`backend/app/templates/emails/`), dispatched via `SmtpEmailProvider` or `TestAdapterEmailProvider` using `FOR UPDATE` row claiming (`claim_for_processing`) and transient exponential backoff retries.

## 7. Security Architecture
- Argon2id password hashing (`argon2-cffi`), opaque SHA-256 hashed server-side sessions (`admin_sessions`), `HttpOnly` cookies, in-memory CSRF tokens, `EVENT_STAFF` `assigned_event_id` scoping (`assert_event_access`), pre-LLM privacy refusal regex, CRLF header-injection blocking, masked recipient display, and sanitized error responses.

## 8. Mermaid System Architecture Diagram

```mermaid
flowchart TB
    Attendee([Attendee Browser]) --> ReactUI["React + Vite Frontend (:5173)"]
    Staff([Coordinator / Event Staff]) --> ReactUI

    subgraph FlaskBackend["Flask REST API (:5001)"]
        Routes["Routes: registration_bp, assistant_bp, admin_bp"]
        Auth["Auth, CSRF, RBAC & Rate Limiter"]
        RegSvc["Registration Validation & Capacity Service"]
        FaqRet["FAQ Retrieval Service"]
        ClassSvc["Question Classification Service"]
        ExtSvc["Requirement Extraction Service"]
        FaqSvc["Grounded FAQ Assistant Service"]
        RouteSvc["Special Request & Escalation Routing"]
        AdminSvc["Admin & FAQ Management Services"]
        NotifSvc["Notification Outbox & Dispatcher"]
        EmailSvc["Email Provider Adapter & Jinja2 Templates"]
    end

    ReactUI -->|HTTP JSON / Cookies / X-CSRF-Token| Routes
    Routes --> Auth
    Routes --> RegSvc
    Routes --> FaqSvc
    Routes --> AdminSvc
    Routes --> RouteSvc
    Routes --> NotifSvc

    FaqSvc --> ClassSvc
    FaqSvc --> FaqRet
    FaqSvc --> ExtSvc
    FaqSvc --> RouteSvc
    RegSvc --> ExtSvc
    RegSvc --> NotifSvc
    RouteSvc --> NotifSvc
    NotifSvc --> EmailSvc

    RegSvc --> MySQL[("MySQL InnoDB (:3306)<br/>14 Relational Tables")]
    FaqRet --> MySQL
    ExtSvc --> MySQL
    RouteSvc --> MySQL
    AdminSvc --> MySQL
    NotifSvc --> MySQL

    FaqSvc -.->|Optional HTTPS JSON| LLM["External LLM API (Gemini / OpenAI)"]
    ClassSvc -.->|Optional HTTPS JSON| LLM
    ExtSvc -.->|Optional HTTPS JSON| LLM
    EmailSvc -.->|Optional SMTP / Test Adapter| SMTP["SMTP Server / Mailpit"]
```

## 9. Complete Data Flows
1. **Registration Flow:** `RegistrationPage` -> `POST /api/registrations` -> `validate_registration_payload` -> `register_attendee` (`FOR UPDATE` + insert `attendees` + commit) -> `notify_registration_confirmed` (outbox + email) -> `analyze_registration_notes_post_commit` -> `route_special_requests_from_analysis` (`special_requests` + `staff_internal_alerts` + `request_activity_history` + `SPECIAL_REQUEST_RECEIVED` / `STAFF_REQUEST_ALERT`).
2. **Assistant Flow:** `ChatAssistant` -> `POST /api/assistant/message` -> rate limit & privacy check -> `classify_question` -> (if accommodation) `extract_requirements` + `route_special_requests_from_analysis` -> (if FAQ) `retrieve_relevant_faqs` + LLM + `_validate_and_normalize_ai_output` -> (if unanswered & trusted) `route_escalation_from_chat` (`escalations` + coordinator alert + `ESCALATION_CREATED`).
