# System Architecture — AI-Powered Event Registration Assistant

**Academic Context:** Case Study No. 167 (AI and Prompt Engineering)  
**Phase:** Phase 1 — Project Foundation and System Architecture  

---

## 1. Architectural Overview

The **AI-Powered Event Registration Assistant** follows a **four-tier, cleanly decoupled architecture** separating presentation, deterministic application logic, relational persistence, and probabilistic AI reasoning:

1. **Frontend Layer (React + Vite + JavaScript + CSS)** — Single-Page Application (SPA) delivering public registration, the AI FAQ/assistant chat widget, and the protected administrative portal.
2. **Backend Layer (Python + Flask REST API)** — Authoritative application server handling HTTP routing, schema validation, authentication/RBAC, transactional database operations, notification orchestration, and LLM output verification.
3. **Database Layer (MySQL Relational Database)** — ACID-compliant persistence using InnoDB row-level locking, foreign keys, unique constraints, and indexes to enforce data integrity and capacity limits.
4. **AI Integration Layer (Configurable LLM Provider + Prompt Repository)** — Dedicated, provider-agnostic AI service executing isolated prompts for grounded FAQ answering, requirement extraction, question classification, and accessibility/special-request detection via structured JSON outputs.

---

## 2. Core Architectural Principle: Deterministic vs. Probabilistic Boundary

> [!IMPORTANT]
> **AI must NEVER make deterministic business decisions.**

All business-critical invariants are enforced strictly by **Backend Python logic** and **MySQL database constraints**:

- **Mandatory field validation:** Enforced by backend request schemas (`backend/app/schemas/`) before any processing.
- **Duplicate registration prevention:** Enforced via email normalization (`TRIM` + `LOWER`) in the backend paired with a database-level `UNIQUE` constraint on `(event_id, normalized_email)`.
- **Event capacity management:** Enforced inside a MySQL ACID transaction using row-level locking (`SELECT ... FOR UPDATE` on `events`) and atomic counter verification (`confirmed_count < max_capacity`).
- **AI output validation:** Every structured JSON payload returned by the LLM is parsed and validated against strict schemas in the backend before creating `special_requests`, `escalations`, or rendering responses to users.
- **No autonomous approval:** AI may identify and route a special accommodation request, but only an authorized administrator can transition its status to `APPROVED` or `REJECTED`.

---

## 3. Component Responsibilities

### 3.1 Frontend Layer (`frontend/`)
- **Registration Interface:** Collects attendee details, optional accessibility/dietary/special accommodation notes, performs client-side UX validation, and displays deterministic registration confirmations or clear capacity/duplicate error messages.
- **AI Assistant Chat Interface:** Allows prospective or registered attendees to ask event questions, displays grounded answers with source attribution, indicates when a question has been escalated to a coordinator, and never exposes other attendees' data.
- **Admin Dashboard:** Authenticated overview showing event capacity utilization, confirmed registration counts, pending special requests, and open escalations.
- **Attendee Management Interface:** Paginated, searchable attendee list restricted strictly to authenticated admins.
- **Special Request & Escalation Management Interface:** Enables coordinators to review, filter, add internal notes, and update statuses (`PENDING`, `IN_REVIEW`, `APPROVED`, `REJECTED`, `RESOLVED`) for accessibility/special requests and escalated questions.

### 3.2 Backend Layer (`backend/`)
- **API Routing & Request Validation:** Exposes REST endpoints (`routes/`), enforces HTTP methods, validates and sanitizes JSON payloads (`schemas/`).
- **Registration & Capacity Engine:** Normalizes email addresses, executes transactional registration checks, prevents duplicates, enforces capacity limits, and logs registration acknowledgements.
- **Authentication & RBAC:** Verifies admin credentials (salted password hashes), issues and validates bearer tokens (JWT), and protects all `/api/admin/*` endpoints.
- **Approved FAQ Retrieval:** Queries active, approved `faq_entries` and authoritative `events` metadata from MySQL to construct bounded context for the AI service.
- **AI Orchestration & Verification:** Invokes the configurable LLM provider via `ai_service.py`, supplies isolated prompt templates from `prompts/`, validates JSON responses, and routes validated special requests (`special_requests`) or unanswered queries (`escalations`).
- **Notification & Audit Logging:** Generates registration acknowledgements and records notification delivery states in `notification_logs`.
- **PII-Safe Logging & Error Handling:** Centralized exception handlers emitting structured error envelopes without leaking stack traces, secrets, or sensitive personal/accommodation data into logs.

### 3.3 Database Layer (`database/` & MySQL)
- Stores authoritative `events` metadata and capacity counters.
- Stores `attendees` registrations with uniqueness guarantees.
- Stores coordinator-approved `faq_entries` for grounded AI responses.
- Stores `special_requests` (including accessibility and accommodation requirements).
- Stores unanswered or sensitive queries in `escalations`.
- Stores `admin_users` credentials and roles.
- Stores `notification_logs` for acknowledgement and escalation auditability.

### 3.4 AI Layer (`backend/app/prompts/` & `backend/app/services/ai_*`)
- **Requirement Extraction:** Extracts structured needs (accessibility, dietary, seating, language) from free-text registration notes or chat messages.
- **Question Classification:** Categorizes attendee inquiries into predefined operational categories.
- **Accessibility & Special Request Identification:** Flags accommodation needs with category and urgency without claiming approval.
- **Grounded FAQ Answering:** Answers event questions strictly using the supplied approved `faq_entries` and `events` context.
- **Escalation Detection:** Flags out-of-scope, ungrounded, ambiguous, or human-sensitive questions for coordinator follow-up.

---

## 4. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend Layer (React + Vite SPA)"]
        RegUI["Registration Form"]
        ChatUI["AI Assistant Chat UI"]
        AdminUI["Admin Dashboard & Management UI"]
    end

    subgraph Server["Backend Layer (Python + Flask REST API)"]
        AuthMW["Auth & RBAC Middleware"]
        Routes["REST API Routes"]
        Val["Schema Validator & Sanitizer"]
        RegSvc["Registration & Capacity Service"]
        AISvc["AI Orchestration Service"]
        AdminSvc["Admin & Request Service"]
        NotifSvc["Acknowledgement & Notification Service"]
        Prompts["Prompt Templates (Isolated)"]
    end

    subgraph Data["Database Layer (MySQL 8 InnoDB)"]
        DB_Events[("events")]
        DB_Att[("attendees")]
        DB_FAQ[("faq_entries")]
        DB_Req[("special_requests")]
        DB_Esc[("escalations")]
        DB_Admin[("admin_users")]
        DB_Notif[("notification_logs")]
    end

    subgraph AI["AI Integration Layer"]
        LLM["Configurable LLM API Provider"]
    end

    RegUI -->|"POST /api/registrations"| Routes
    ChatUI -->|"POST /api/assistant/message"| Routes
    RegUI -->|"GET /api/event-info"| Routes
    AdminUI -->|"Admin REST Calls + Bearer JWT"| AuthMW
    AuthMW --> Routes

    Routes --> Val
    Val --> RegSvc
    Val --> AISvc
    Val --> AdminSvc

    RegSvc -->|"ACID Tx + FOR UPDATE"| DB_Events
    RegSvc -->|"Unique Constraint Check"| DB_Att
    RegSvc --> NotifSvc
    RegSvc -->|"Optional Requirement Check"| AISvc

    AISvc -->|"Load Approved Context"| DB_FAQ
    AISvc -->|"Load Event Facts"| DB_Events
    AISvc --> Prompts
    AISvc <-->|"Structured JSON Contract"| LLM
    AISvc -->|"Validated Output Only"| DB_Req
    AISvc -->|"Validated Output Only"| DB_Esc

    AdminSvc --> DB_Admin
    AdminSvc --> DB_Att
    AdminSvc --> DB_Req
    AdminSvc --> DB_Esc
    NotifSvc --> DB_Notif
```

---

## 5. Component Communication & Data Flows

### 5.1 Attendee Registration Data Flow
1. User submits the React registration form (`POST /api/registrations`).
2. Flask validates mandatory fields (`full_name`, `email`, `event_id`, etc.) and normalizes `email` (trim + lowercase).
3. `RegistrationService` begins a MySQL transaction and executes `SELECT ... FROM events WHERE id = :event_id FOR UPDATE` to lock the event row.
4. Backend verifies `status = 'OPEN'` and `confirmed_count < max_capacity`. If full, it rolls back and returns `409 Conflict` (`EVENT_CAPACITY_FULL`).
5. Backend inserts into `attendees`. If MySQL raises a duplicate key error on `(event_id, normalized_email)`, transaction rolls back and returns `409 Conflict` (`DUPLICATE_REGISTRATION`).
6. Backend atomically increments `events.confirmed_count = confirmed_count + 1`.
7. If the attendee supplied optional accommodation/notes text, the backend invokes the AI Requirement Extraction / Special Request Identification pipeline (or flags directly if structured fields were selected), validates the returned JSON, and inserts linked rows into `special_requests` with initial status `PENDING`.
8. Backend records a registration acknowledgement entry in `notification_logs` (and dispatches confirmation if email transport is enabled) and commits the transaction.
9. API returns `201 Created` with non-sensitive confirmation details (omitting internal notes and other attendees' data).

### 5.2 AI Assistant Chat Data Flow *(Implemented in Phases 5 & 6)*
1. User enters a question in `ChatAssistant.jsx` (`POST /api/assistant/message`).
2. Backend validates input length, `event_id`, `session_id`, applies rate limiting, and refuses privacy/prompt-injection probes safely.
3. `question_classification_service.py` identifies `primary_intent` and `secondary_intents`; when `special_accommodation_request` is detected, `requirement_extraction_service.py` extracts explicitly stated needs and stores validated results in `requirement_analyses`.
4. Informational intents (`event_faq`, `registration_support`, `accessibility_information`) query `faq_retrieval_service.py` (`is_approved = TRUE AND is_active = TRUE`) and invoke `llm_service.py`, validating every cited `faq_id` against the retrieved subset.
5. *(Planned Phase 7)* Routing stored analyses into coordinator `special_requests` / `escalations` queues and sending notifications.

### 5.3 Administrative Management Data Flow *(Implemented in Phase 4)*
1. Coordinator authenticates via `POST /api/admin/auth/login`; backend verifies Argon2id password hash against `admin_users`, records a hashed session in `admin_sessions`, and sets an `HttpOnly`, `SameSite=Lax` cookie alongside a memory-held `csrf_token`.
2. Coordinator accesses protected endpoints (`GET /api/admin/dashboard/summary`, `GET /api/admin/attendees`, `GET /api/admin/attendees/{id}`, `GET /api/admin/requests`).
3. `@require_admin()` validates the session cookie hash, expiration, active flag, and `role` (`SUPER_ADMIN` or `COORDINATOR`); `POST /api/admin/auth/logout` also validates `X-CSRF-Token` and revokes the session in MySQL.
4. *(Planned later phases)* Updates to `special_requests`, `escalations`, and `notification_logs`.

---

## 6. Privacy and Security Architecture Summary

| Security Control | Implementation Strategy |
| :--- | :--- |
| **Secrets Management** | All API keys, DB credentials, and JWT signing secrets loaded exclusively from environment variables (`.env` excluded via `.gitignore`). |
| **Input Validation & Sanitization** | Strict schema validation on all request payloads, bounded string lengths, enum enforcement, parameterized SQL queries (preventing SQL injection), and prompt-injection delimiters around user text. |
| **Password Hashing** | `admin_users.password_hash` stored using Argon2id (or bcrypt with cost >= 12); plaintext passwords never logged or returned. |
| **Role-Based Access Control (RBAC)** | Decorator/middleware enforcing valid JWT and role checks (`COORDINATOR`, `SUPER_ADMIN`) on all `/api/admin/*` routes. |
| **Protected Admin APIs** | Public users can only access `GET /api/event-info`, `POST /api/registrations`, `POST /api/assistant/message`, and `GET /api/health`. All attendee listings and request queues require admin auth. |
| **Restricted Attendee Access** | Public endpoints never return attendee lists, emails, counts of individuals, or PII of other registrants. |
| **Special Accommodation Privacy** | Accommodation details are stored in `special_requests` with restricted admin visibility, minimized in AI prompts, and masked/redacted in application logs. |
| **Database Access Control** | Dedicated least-privilege MySQL application user (no `DROP`/`GRANT` in runtime credentials) and non-public network binding. |
| **PII-Safe Logging** | Structured logs omit emails, phone numbers, accommodation descriptions, authorization headers, and raw prompt payloads containing PII. |
| **LLM Output Validation** | Strict JSON schema validation + enum checks + deterministic fallback if LLM output fails parsing, cites unknown FAQ IDs, or violates policy constraints. |
| **Phase 7 Request Routing & Escalation** | Post-commit AI requirement extraction routes validated special requests (`special_requests`) idempotently; validated unanswered FAQ queries route to `escalations`. Enforces RBAC (`SUPER_ADMIN`, `COORDINATOR`, event-scoped `EVENT_STAFF`), status transition validation (`409 INVALID_STATUS_TRANSITION`), `staff_internal_notes`, `request_activity_history`, and DB-backed `staff_internal_alerts`. |
| **Phase 8 Outbox & Email Notifications** | DB-backed outbox (`notification_logs` + `notification_attempts`) with idempotent `idempotency_key` deduplication, atomic `FOR UPDATE` dispatch locking, transient/permanent retry classification, Jinja2 autoescaped HTML+text templates, configurable SMTP/test-adapter provider abstraction, masked recipient monitoring, and header-injection protection. |
