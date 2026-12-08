# Database Design — MySQL Relational Schema

**Database Engine:** MySQL 8.x (InnoDB Storage Engine, `utf8mb4` character set, `utf8mb4_unicode_ci` collation)  
**Implementation Status (Phase 6):** Core schema + `admin_sessions` + `faq_entries.is_active` + `assistant_turns` + `requirement_analyses` deployed via `database/schema.sql` and migrations `001`–`004`. Active runtime operations use `events`, `attendees`, `admin_users`, `admin_sessions`, `faq_entries`, `assistant_turns`, `requirement_analyses`, and read-only `special_requests`.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    events ||--o{ attendees : "hosts"
    events ||--o{ faq_entries : "defines"
    events ||--o{ special_requests : "receives"
    events ||--o{ escalations : "tracks"
    attendees ||--o{ special_requests : "submits"
    attendees ||--o{ escalations : "raises"
    attendees ||--o{ notification_logs : "receives"
    admin_users ||--o{ faq_entries : "approves"
    admin_users ||--o{ special_requests : "reviews"
    admin_users ||--o{ escalations : "resolves"

    events {
        BIGINT_UNSIGNED id PK
        VARCHAR title
        TEXT description
        DATETIME start_time
        DATETIME end_time
        VARCHAR venue_name
        INT_UNSIGNED max_capacity
        INT_UNSIGNED confirmed_count
        ENUM status
    }

    attendees {
        BIGINT_UNSIGNED id PK
        BIGINT_UNSIGNED event_id FK
        VARCHAR full_name
        VARCHAR email
        VARCHAR normalized_email
        VARCHAR phone
        VARCHAR organization
        ENUM registration_status
        TIMESTAMP registered_at
    }

    faq_entries {
        BIGINT_UNSIGNED id PK
        BIGINT_UNSIGNED event_id FK
        VARCHAR category
        VARCHAR question
        TEXT answer
        BOOLEAN is_approved
        BIGINT_UNSIGNED approved_by FK
    }

    special_requests {
        BIGINT_UNSIGNED id PK
        BIGINT_UNSIGNED event_id FK
        BIGINT_UNSIGNED attendee_id FK
        ENUM request_type
        TEXT description
        ENUM priority
        ENUM status
        ENUM source_channel
        BIGINT_UNSIGNED reviewed_by FK
    }

    escalations {
        BIGINT_UNSIGNED id PK
        BIGINT_UNSIGNED event_id FK
        BIGINT_UNSIGNED attendee_id FK
        VARCHAR session_id
        TEXT user_question
        VARCHAR question_category
        TEXT escalation_reason
        ENUM status
        BIGINT_UNSIGNED assigned_to FK
    }

    admin_users {
        BIGINT_UNSIGNED id PK
        VARCHAR username
        VARCHAR email
        VARCHAR password_hash
        ENUM role
        BOOLEAN is_active
    }

    notification_logs {
        BIGINT_UNSIGNED id PK
        BIGINT_UNSIGNED event_id FK
        BIGINT_UNSIGNED attendee_id FK
        VARCHAR recipient_email
        ENUM notification_type
        ENUM channel
        ENUM delivery_status
    }
```

---

## 2. Table Specifications

### 2.1 `events`
Stores authoritative event configuration, schedule, venue, and real-time capacity counters.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Unique event identifier |
| `event_code` | `VARCHAR(50)` | `NOT NULL` | `UNIQUE` (`uq_events_code`) | Short immutable identifier (e.g., `AI-SUMMIT-2026`) |
| `title` | `VARCHAR(200)` | `NOT NULL` | — | Official event title |
| `description` | `TEXT` | `NOT NULL` | — | Approved overview used for UI and AI grounding |
| `start_time` | `DATETIME` | `NOT NULL` | — | Event start timestamp (UTC or documented TZ) |
| `end_time` | `DATETIME` | `NOT NULL` | — | Event end timestamp (`CHECK (end_time > start_time)`) |
| `timezone` | `VARCHAR(64)` | `NOT NULL` | `DEFAULT 'UTC'` | IANA timezone name (e.g., `Asia/Kolkata`) |
| `venue_name` | `VARCHAR(255)` | `NOT NULL` | — | Venue name and address/room details |
| `registration_deadline` | `DATETIME` | `NULL` | — | Optional cutoff timestamp for registration |
| `max_capacity` | `INT UNSIGNED` | `NOT NULL` | `CHECK (max_capacity > 0)` | Maximum permitted confirmed attendees |
| `confirmed_count` | `INT UNSIGNED` | `NOT NULL` | `DEFAULT 0` | Atomic count of `CONFIRMED` attendees (`CHECK (confirmed_count <= max_capacity)`) |
| `status` | `ENUM('DRAFT','OPEN','FULL','CLOSED','CANCELLED')` | `NOT NULL` | `DEFAULT 'DRAFT'` | Registration lifecycle state |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_events_code (event_code)`
- `INDEX idx_events_status_start (status, start_time)` — Fast lookup of open upcoming events.

---

### 2.2 `attendees`
Stores registered attendee records with strict per-event email uniqueness.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Unique attendee record ID |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE RESTRICT`) | Registered event |
| `registration_code` | `VARCHAR(32)` | `NOT NULL` | `UNIQUE` (`uq_attendees_reg_code`) | Public confirmation reference (e.g., `REG-8F3A21`) |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | — | Attendee full name |
| `email` | `VARCHAR(255)` | `NOT NULL` | — | Submitted email (trimmed) |
| `normalized_email` | `VARCHAR(255)` | `NOT NULL` | — | Lowercased, canonicalized email for uniqueness checks |
| `phone` | `VARCHAR(30)` | `NULL` | — | Optional contact phone number |
| `organization` | `VARCHAR(150)` | `NULL` | — | Optional institution or company |
| `ticket_type` | `ENUM('GENERAL','STUDENT','SPEAKER')` | `NOT NULL` | `DEFAULT 'GENERAL'` | Registration tier (`GENERAL`, `STUDENT`, `SPEAKER`) |
| `registration_status` | `ENUM('CONFIRMED','CANCELLED')` | `NOT NULL` | `DEFAULT 'CONFIRMED'` | Current registration status |
| `notes_submitted` | `TEXT` | `NULL` | — | Raw optional registration notes submitted by user |
| `registered_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Registration timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last modification timestamp |

**Unique Constraints & Indexes:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_attendees_reg_code (registration_code)`
- `UNIQUE KEY uq_attendees_event_email (event_id, normalized_email)` — Database-level duplicate registration prevention.
- `INDEX idx_attendees_event_status (event_id, registration_status, registered_at)` — Supports paginated admin attendee queries.
- `INDEX idx_attendees_name (full_name)` — Supports admin name search.
- `INDEX idx_attendees_norm_email (normalized_email)` — Supports admin email search (added in migration 002).
- `INDEX idx_attendees_reg_at (registered_at)` — Supports registration date-range filters and chronological sorting (added in migration 002).

> **Note on Re-registration if Cancelled:** In Phase 1, uniqueness is strict on `(event_id, normalized_email)` so cancelled records remain auditable; Phase 2 can clarify whether cancelled users reactivate the existing row rather than inserting a duplicate.

---

### 2.3 `faq_entries`
Stores coordinator-approved event knowledge used as the exclusive grounding source for AI FAQ answering.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | FAQ entry ID |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE CASCADE`) | Associated event |
| `category` | `VARCHAR(80)` | `NOT NULL` | — | Topic category (e.g., `SCHEDULE`, `VENUE`, `ACCESSIBILITY`, `POLICY`) |
| `question` | `VARCHAR(500)` | `NOT NULL` | — | Canonical question text |
| `answer` | `TEXT` | `NOT NULL` | — | Approved authoritative answer |
| `keywords` | `VARCHAR(255)` | `NULL` | — | Optional search keywords/tags |
| `is_approved` | `BOOLEAN` | `NOT NULL` | `DEFAULT FALSE` | Only `TRUE` entries may be exposed to public AI grounding |
| `is_active` | `BOOLEAN` | `NOT NULL` | `DEFAULT TRUE` | Organizer activation flag (`TRUE` required for public AI grounding; added in Migration 003) |
| `approved_by` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `admin_users(id)` (`ON DELETE SET NULL`) | Admin who approved the entry |
| `display_order` | `INT UNSIGNED` | `NOT NULL` | `DEFAULT 0` | Ordering hint |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:**
- `PRIMARY KEY (id)`
- `INDEX idx_faq_event_approved (event_id, is_approved, category)` — Fast retrieval of approved FAQs per event.
- `INDEX idx_faq_event_approved_active (event_id, is_approved, is_active, display_order)` — Public active+approved FAQ retrieval (added in Migration 003).

### 2.3b `assistant_turns` *(Added in Migration 003)*
Stores bounded, session-isolated conversation turns keyed by `(event_id, session_token_hash)`.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Turn message ID |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE CASCADE`) | Event context |
| `session_token_hash` | `CHAR(64)` | `NOT NULL` | — | SHA-256 hash of client chat `session_id` |
| `role` | `ENUM('user','assistant')` | `NOT NULL` | — | Message speaker role |
| `content` | `TEXT` | `NOT NULL` | — | Turn text |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Message timestamp |

**Indexes:** `PRIMARY KEY (id)`, `INDEX idx_assistant_turns_lookup (event_id, session_token_hash, created_at)`.

---

### 2.4 `special_requests`
Stores accessibility, dietary, medical, or special accommodation requests extracted from registration or chat, managed by coordinators.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Request ID |
| `request_reference` | `VARCHAR(32)` | `NULL` | `UNIQUE` (`uq_sr_reference`) | Human-readable ID (`REQ-00001+`, Migration 005) |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE RESTRICT`) | Event reference |
| `attendee_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `attendees(id)` (`ON DELETE SET NULL`) | Linked attendee (nullable if captured in pre-registration chat with contact info) |
| `requester_email` | `VARCHAR(255)` | `NULL` | — | Normalized contact email when `attendee_id` is absent |
| `request_type` | `ENUM('ACCESSIBILITY','MOBILITY','VISUAL_HEARING','DIETARY','SEATING','LANGUAGE','MEDICAL','OTHER')` | `NOT NULL` | — | Normalized accommodation category |
| `requirement_category` | `VARCHAR(64)` | `NULL` | — | Raw Phase 6 category label (Migration 005) |
| `description` | `TEXT` | `NOT NULL` | — | Extracted accommodation summary (restricted PII/sensitive field) |
| `original_request_text` | `TEXT` | `NULL` | — | Preserved verbatim attendee text (Migration 005) |
| `source_channel` | `ENUM('REGISTRATION_FORM','AI_CHAT','ADMIN_ENTRY')` | `NOT NULL` | — | Origin of the request |
| `source_reference` | `VARCHAR(128)` | `NULL` | — | Registration code or chat session ref (Migration 005) |
| `ai_confidence` | `DECIMAL(4,3)` | `NULL` | — | Validated AI extraction confidence (`0.000`–`1.000`) |
| `priority` | `ENUM('LOW','MEDIUM','HIGH','URGENT')` | `NOT NULL` | `DEFAULT 'MEDIUM'` | Triage priority (`ACCESSIBILITY`/`MEDICAL` default `HIGH`) |
| `status` | `ENUM('PENDING','IN_REVIEW','PENDING_REVIEW','UNASSIGNED','ASSIGNED','IN_PROGRESS','AWAITING_ATTENDEE','RESOLVED','CLOSED','APPROVED','REJECTED','FULFILLED')` | `NOT NULL` | `DEFAULT 'UNASSIGNED'` | Coordinator workflow status (never auto-approved by AI) |
| `coordinator_notes` | `TEXT` | `NULL` | — | Internal admin review notes |
| `assigned_staff_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `admin_users(id)` (`ON DELETE SET NULL`) | Assigned staff/coordinator (Migration 005) |
| `analysis_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `requirement_analyses(id)` (`ON DELETE SET NULL`) | Source Phase 6 analysis ID (Migration 005) |
| `idempotency_key` | `VARCHAR(128)` | `NULL` | `UNIQUE` (`uq_sr_idempotency`) | Deduplication hash key (Migration 005) |
| `reviewed_by` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `admin_users(id)` (`ON DELETE SET NULL`) | Reviewing coordinator |
| `reviewed_at` | `TIMESTAMP` | `NULL` | — | Review timestamp |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:**
- `PRIMARY KEY (id)`
- `INDEX idx_sr_event_status_priority (event_id, status, priority)` — Admin triage queue filtering.
- `INDEX idx_sr_attendee (attendee_id)` — Lookup requests by attendee.
- `INDEX idx_sr_type (request_type)` — Filtering by accessibility/accommodation category.

---

### 2.5 `escalations`
Stores unanswered, low-confidence, out-of-scope, or human-intervention-required attendee questions routed for coordinator follow-up.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Escalation ticket ID |
| `escalation_reference` | `VARCHAR(32)` | `NULL` | `UNIQUE` (`uq_esc_reference`) | Human-readable ID (`ESC-00001+`, Migration 005) |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE RESTRICT`) | Event reference |
| `attendee_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `attendees(id)` (`ON DELETE SET NULL`) | Linked attendee if known |
| `session_id` | `VARCHAR(64)` | `NOT NULL` | — | Chat session correlation ID |
| `requester_email` | `VARCHAR(255)` | `NULL` | — | Optional follow-up email provided by user |
| `user_question` | `TEXT` | `NOT NULL` | — | Original attendee inquiry |
| `question_category` | `VARCHAR(80)` | `NOT NULL` | — | AI classification label (validated enum) |
| `escalation_reason` | `VARCHAR(255)` | `NOT NULL` | — | Why AI/backend escalated (`NO_APPROVED_FAQ`, `POLICY_EDGE_CASE`, `USER_REQUESTED_HUMAN`, `LOW_CONFIDENCE`, `SENSITIVE_ACCOMMODATION`, `AI_VALIDATION_FALLBACK`) |
| `ai_confidence` | `DECIMAL(4,3)` | `NULL` | — | AI confidence score if available |
| `status` | `ENUM('OPEN','UNANSWERED','PENDING_ASSIGNMENT','ASSIGNED','IN_PROGRESS','AWAITING_CLARIFICATION','ANSWERED','RESOLVED','CLOSED','DISMISSED')` | `NOT NULL` | `DEFAULT 'PENDING_ASSIGNMENT'` | Coordinator resolution state |
| `resolution_notes` | `TEXT` | `NULL` | — | Coordinator response/resolution summary |
| `assigned_to` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `admin_users(id)` (`ON DELETE SET NULL`) | Assigned coordinator |
| `idempotency_key` | `VARCHAR(128)` | `NULL` | `UNIQUE` (`uq_esc_idempotency`) | Deduplication hash key (Migration 005) |
| `resolved_at` | `TIMESTAMP` | `NULL` | — | Resolution timestamp |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:**
- `PRIMARY KEY (id)`
- `INDEX idx_esc_event_status (event_id, status, created_at)` — Admin escalation queue.
- `INDEX idx_esc_session (session_id)` — Traceability per chat session.

---

### 2.6 `admin_users`
Stores authorized coordinator and administrator accounts for protected management endpoints.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Admin ID |
| `username` | `VARCHAR(64)` | `NOT NULL` | `UNIQUE` (`uq_admin_username`) | Unique login username |
| `email` | `VARCHAR(255)` | `NOT NULL` | `UNIQUE` (`uq_admin_email`) | Normalized admin email |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | — | Coordinator display name |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | — | Salted Argon2id or bcrypt hash |
| `role` | `ENUM('COORDINATOR','SUPER_ADMIN','EVENT_STAFF')` | `NOT NULL` | `DEFAULT 'COORDINATOR'` | RBAC role (`EVENT_STAFF` added Migration 005) |
| `assigned_event_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE SET NULL`) | Optional event scope restriction (Migration 005) |
| `is_active` | `BOOLEAN` | `NOT NULL` | `DEFAULT TRUE` | Account enablement flag |
| `last_login_at` | `TIMESTAMP` | `NULL` | — | Last successful authentication timestamp |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_admin_username (username)`
- `UNIQUE KEY uq_admin_email (email)`
- `INDEX idx_admin_role_active (role, is_active)`

### 2.6b `admin_sessions` *(Added in Migration 002)*
Stores hashed opaque administrator session tokens backing `HttpOnly` cookie authentication, CSRF token binding, expiration, and explicit logout revocation.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Session ID |
| `admin_user_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `admin_users(id)` (`ON DELETE CASCADE`) | Authenticated admin |
| `token_hash` | `CHAR(64)` | `NOT NULL` | `UNIQUE` (`uq_admin_sessions_token_hash`) | SHA-256 hash of `HttpOnly` cookie token |
| `csrf_token` | `VARCHAR(128)` | `NOT NULL` | — | Per-session CSRF validation token |
| `expires_at` | `DATETIME` | `NOT NULL` | — | UTC session expiration timestamp |
| `revoked_at` | `DATETIME` | `NULL` | — | UTC revocation timestamp on logout |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |

**Indexes:** `PRIMARY KEY (id)`, `UNIQUE KEY uq_admin_sessions_token_hash (token_hash)`, `INDEX idx_admin_sessions_user_active (admin_user_id, revoked_at, expires_at)`.

---

### 2.7 `notification_logs` & `notification_attempts` *(Extended in Migration 006 — Phase 8)*
Maintains a transactional outbox and per-attempt delivery audit history for registration confirmations, special-request acknowledgements, staff alerts, assignments, status updates, and escalation emails.

| Column (`notification_logs`) | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Notification ID |
| `notification_reference` | `VARCHAR(32)` | `NULL` | `UNIQUE` (`uq_notif_reference`) | Human-readable ref (`NTF-00001+`) |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE RESTRICT`) | Event reference |
| `attendee_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `attendees(id)` (`ON DELETE SET NULL`) | Target attendee (if applicable) |
| `request_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `special_requests(id)` (`ON DELETE SET NULL`) | Linked special request |
| `escalation_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `escalations(id)` (`ON DELETE SET NULL`) | Linked escalation |
| `recipient_email` | `VARCHAR(255)` | `NOT NULL` | — | Destination email (masked in admin responses) |
| `notification_type` | `ENUM('REGISTRATION_ACK','SPECIAL_REQUEST_RECEIVED','SPECIAL_REQUEST_UPDATED','ESCALATION_ALERT','STAFF_REQUEST_ALERT','REQUEST_ASSIGNED','REQUEST_STATUS_UPDATE','ESCALATION_CREATED')` | `NOT NULL` | — | Business trigger type |
| `channel` | `ENUM('EMAIL','IN_APP','LOG_ONLY')` | `NOT NULL` | `DEFAULT 'EMAIL'` | Delivery channel |
| `subject` | `VARCHAR(255)` | `NOT NULL` | — | Notification subject (sanitized, no sensitive details) |
| `template_name` | `VARCHAR(120)` | `NULL` | — | Template base filename |
| `payload_summary` | `JSON` | `NULL` | — | Non-sensitive template rendering context |
| `delivery_status` | `ENUM('pending','processing','sent','failed','retry_scheduled','cancelled')` | `NOT NULL` | `DEFAULT 'pending'` | Outbox delivery state |
| `provider_name` | `VARCHAR(40)` | `NULL` | — | Provider adapter used (`smtp`, `test_adapter`, `disabled`) |
| `provider_message_id` | `VARCHAR(255)` | `NULL` | — | Provider SMTP/API Message-ID |
| `idempotency_key` | `VARCHAR(128)` | `NULL` | `UNIQUE` (`uq_notif_idempotency`) | SHA-256 deduplication key |
| `retry_count` | `INT UNSIGNED` | `NOT NULL` | `DEFAULT 0` | Completed retry count |
| `max_retries` | `INT UNSIGNED` | `NOT NULL` | `DEFAULT 3` | Maximum retry budget |
| `next_retry_at` | `TIMESTAMP` | `NULL` | — | Scheduled exponential backoff retry time |
| `last_error_code` | `VARCHAR(64)` | `NULL` | — | Sanitized provider error code |
| `error_message` | `VARCHAR(500)` | `NULL` | — | Sanitized failure diagnostic (no secrets/PII) |
| `sent_at` | `TIMESTAMP` | `NULL` | — | Actual delivery timestamp |
| `last_attempt_at` | `TIMESTAMP` | `NULL` | — | Last dispatch claim timestamp |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**`notification_attempts`:** Tracks `id`, `notification_id` (`FK -> notification_logs(id) ON DELETE CASCADE`), `attempt_number`, `provider_name`, `attempt_status` (`sent`/`failed`/`retry_scheduled`), `provider_message_id`, `error_code`, `error_message`, `attempted_at`.

### 2.8 `requirement_analyses` *(Added in Migration 004 — Phase 6)*
Stores validated AI requirement extraction and classification outputs from registration notes and chat messages for Phase 7 routing.

| Column | Data Type | Nullability | Key / Constraint | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | `NOT NULL` | `PRIMARY KEY`, `AUTO_INCREMENT` | Analysis record ID |
| `event_id` | `BIGINT UNSIGNED` | `NOT NULL` | `FOREIGN KEY` -> `events(id)` (`ON DELETE CASCADE`) | Target event |
| `attendee_id` | `BIGINT UNSIGNED` | `NULL` | `FOREIGN KEY` -> `attendees(id)` (`ON DELETE SET NULL`) | Linked attendee (when `source_type = 'REGISTRATION_FORM'`) |
| `source_type` | `ENUM('REGISTRATION_FORM','AI_CHAT')` | `NOT NULL` | — | Input origin |
| `source_reference` | `VARCHAR(128)` | `NULL` | — | `registration_code` or hashed chat session reference |
| `raw_text` | `TEXT` | `NOT NULL` | — | Original submitted text |
| `primary_intent` | `VARCHAR(64)` | `NOT NULL` | — | Validated primary classification label |
| `secondary_intents` | `JSON` | `NULL` | — | Validated secondary classification labels |
| `classification_status` | `VARCHAR(32)` | `NOT NULL` | `DEFAULT 'COMPLETED'` | Classification validation state |
| `extracted_requirements` | `JSON` | `NULL` | — | Validated extracted items with verbatim `evidence_text` |
| `clarification_needed` | `BOOLEAN` | `NOT NULL` | `DEFAULT FALSE` | Clarification recommended flag |
| `human_review_recommended` | `BOOLEAN` | `NOT NULL` | `DEFAULT FALSE` | Coordinator review flag |
| `analysis_status` | `ENUM('PENDING','COMPLETED','FAILED')` | `NOT NULL` | `DEFAULT 'PENDING'` | Processing state (supports safe retry) |
| `error_code` | `VARCHAR(64)` | `NULL` | — | Diagnostic code if failed |
| `created_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP` | Creation timestamp |
| `updated_at` | `TIMESTAMP` | `NOT NULL` | `DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | Last update timestamp |

**Indexes:** `PRIMARY KEY (id)`, `INDEX idx_ra_event_status (event_id, analysis_status, created_at)`, `INDEX idx_ra_attendee (attendee_id)`, `INDEX idx_ra_source (source_type, source_reference)`.

### 2.9 `request_activity_history`, `staff_internal_notes`, `staff_internal_alerts` *(Added in Migration 005 — Phase 7)*
- `request_activity_history`: immutable audit trail (`entity_type`, `entity_id`, `actor_admin_id`, `action`, `previous_value`, `new_value`, `created_at`).
- `staff_internal_notes`: protected coordinator/staff coordination notes (`entity_type`, `entity_id`, `author_admin_id`, `note_text`, timestamps), never exposed publicly.
- `staff_internal_alerts`: database-backed internal alerts (`event_id`, `entity_type`, `entity_id`, `target_role`, `target_admin_id`, `title`, `is_read`, unique `idempotency_key`).

---

## 3. Safe Registration Transaction Design (Concurrency & Integrity)

To prevent race conditions (overbooking capacity or duplicate registrations under concurrent requests), registration MUST execute inside an explicit MySQL InnoDB transaction using **pessimistic row-level locking**.

### 3.1 Step-by-Step Transaction Flow
1. **Pre-Transaction Backend Normalization & Validation:**
   - Validate all mandatory fields (`event_id`, `full_name`, `email`, etc.).
   - Normalize email: `normalized_email = email.strip().lower()`.
2. **Begin ACID Transaction (`START TRANSACTION`):**
   - Acquire exclusive row lock on the target event:
     ```sql
     SELECT id, max_capacity, confirmed_count, status, registration_deadline
     FROM events
     WHERE id = :event_id
     FOR UPDATE;
     ```
   - Verify the event exists (`404` if missing), `status = 'OPEN'` (`409` if `CLOSED`/`FULL`/`CANCELLED`), and `NOW() <= registration_deadline` if set.
   - Verify capacity: `confirmed_count < max_capacity`. If `confirmed_count >= max_capacity`, `ROLLBACK` and return `409 Conflict (EVENT_CAPACITY_FULL)`.
3. **Insert Attendee Record (Database-Level Duplicate Prevention):**
   - Insert into `attendees` with `(event_id, registration_code, full_name, email, normalized_email, ...)`.
   - If MySQL raises integrity error `1062 (ER_DUP_ENTRY)` on `uq_attendees_event_email`, immediately `ROLLBACK` and return `409 Conflict (DUPLICATE_REGISTRATION)`.
4. **Update Confirmed Count Atomically:**
   - Before inserting, backend verifies both `events.confirmed_count < max_capacity` AND `COUNT(*) FROM attendees WHERE event_id = :event_id AND registration_status = 'CONFIRMED' < max_capacity` inside the locked transaction.
   - Execute:
     ```sql
     UPDATE events
     SET confirmed_count = confirmed_count + 1,
         status = CASE WHEN confirmed_count + 1 >= max_capacity THEN 'FULL' ELSE status END
     WHERE id = :event_id AND confirmed_count < max_capacity;
     ```
   - Verify `ROW_COUNT() == 1`; otherwise `ROLLBACK`.
5. **Phase 3 Handling of Optional Special Accommodation Notes:**
   - In Phase 3, optional `accommodation_notes` (`special_requirements`) are stored directly on `attendees.notes_submitted` within the same transaction. AI requirement extraction, `special_requests` routing, and automated `notification_logs` dispatch are deferred to later phases.
6. **Commit (`COMMIT`) or Rollback (`ROLLBACK`):**
   - Any unexpected exception triggers `ROLLBACK`, releasing the `FOR UPDATE` lock and leaving `confirmed_count` and `attendees` completely consistent.
