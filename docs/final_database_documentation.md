# Final Database Documentation — MySQL Schema & Design

**Database Engines:** MySQL 8.x (`InnoDB`, `utf8mb4_unicode_ci`)  
**Databases:** `event_registration_db` (application) and `event_registration_test_db` (isolated pytest suite)

---

## 1. Implemented Tables Overview (14 InnoDB Tables)

| # | Table | Purpose | Primary / Unique Keys |
| :--- | :--- | :--- | :--- |
| 1 | `events` | Approved events, dates, venue, capacity & `confirmed_count` | `PK(id)`, `UQ(event_code)` + 3 `CHECK` constraints |
| 2 | `attendees` | Confirmed attendee registrations & normalized email | `PK(id)`, `UQ(registration_code)`, `UQ(event_id, normalized_email)` |
| 3 | `admin_users` | `COORDINATOR`, `SUPER_ADMIN`, `EVENT_STAFF` accounts | `PK(id)`, `UQ(username)`, `UQ(email)` |
| 4 | `admin_sessions` | Hashed session tokens, CSRF tokens, expiry & revocation | `PK(id)`, `UQ(token_hash)` |
| 5 | `faq_entries` | Organizer-approved (`is_approved`, `is_active`) event FAQs | `PK(id)` |
| 6 | `assistant_turns` | Multi-turn chat conversation turns hashed by `session_id` | `PK(id)` |
| 7 | `requirement_analyses` | Phase 6 extraction & classification outputs (supports retry) | `PK(id)` |
| 8 | `special_requests` | Routed accommodation requests (`UNASSIGNED`..`CLOSED`) | `PK(id)`, `UQ(request_reference)`, `UQ(idempotency_key)` |
| 9 | `escalations` | Escalated unanswered queries (`PENDING_ASSIGNMENT`..`CLOSED`) | `PK(id)`, `UQ(escalation_reference)`, `UQ(idempotency_key)` |
| 10 | `request_activity_history` | Immutable audit history across requests & escalations | `PK(id)` |
| 11 | `staff_internal_notes` | Protected internal coordinator/staff coordination notes | `PK(id)` |
| 12 | `staff_internal_alerts` | DB-backed internal alerts for unread staff portal banner | `PK(id)`, `UQ(idempotency_key)` |
| 13 | `notification_logs` | Transactional email outbox, delivery status & retry state | `PK(id)`, `UQ(notification_reference)`, `UQ(idempotency_key)` |
| 14 | `notification_attempts` | Per-attempt SMTP/provider delivery audit log | `PK(id)` |

---

## 2. Important Business Rules & Concurrency Guarantees
- **Duplicate Prevention:** Application normalizes email (`strip().lower()`) before checking `attendees` inside the registration transaction, backed unconditionally by `UNIQUE KEY uq_attendees_event_email (event_id, normalized_email)`. The same email may register for different `event_id` values.
- **Capacity Enforcement:** `EventModel.lock_event_for_registration` acquires `SELECT ... FOR UPDATE` on `events(id)`, checks `status == 'OPEN'`, deadline, and `confirmed_count < max_capacity`, inserts into `attendees`, and increments `confirmed_count` atomically (`CHECK (confirmed_count <= max_capacity)`). Transient MySQL deadlocks (`1213`) retry safely up to `2` times inside `register_attendee`.
- **Outbox Locking & Idempotency:** `NotificationOutboxModel.claim_for_processing` locks `notification_logs(id)` (`FOR UPDATE`) so parallel workers or duplicate retries cannot double-send `sent` or `processing` rows.

---

## 3. Mermaid Entity Relationship Diagram (Actual 14-Table Schema)

```mermaid
erDiagram
    events ||--o{ attendees : "has registrations"
    events ||--o{ faq_entries : "has FAQs"
    events ||--o{ assistant_turns : "scopes chat history"
    events ||--o{ requirement_analyses : "scopes analyses"
    events ||--o{ special_requests : "receives requests"
    events ||--o{ escalations : "receives escalations"
    events ||--o{ notification_logs : "scopes notifications"
    events ||--o{ staff_internal_alerts : "triggers alerts"
    events ||--o{ admin_users : "optional assigned_event_id"

    admin_users ||--o{ admin_sessions : "authenticates"
    admin_users ||--o{ faq_entries : "approves"
    admin_users ||--o{ special_requests : "assigned_staff / reviewed_by"
    admin_users ||--o{ escalations : "assigned_to"
    admin_users ||--o{ staff_internal_notes : "authors"
    admin_users ||--o{ request_activity_history : "actor_admin_id"
    admin_users ||--o{ staff_internal_alerts : "target_admin_id"

    attendees ||--o{ requirement_analyses : "optional link"
    attendees ||--o{ special_requests : "optional link"
    attendees ||--o{ escalations : "optional link"
    attendees ||--o{ notification_logs : "optional link"

    requirement_analyses ||--o{ special_requests : "analysis_id"
    special_requests ||--o{ notification_logs : "request_id"
    escalations ||--o{ notification_logs : "escalation_id"
    notification_logs ||--o{ notification_attempts : "tracks attempts"
```

---

## 4. Key Schema Relationships & Column Summary
Detailed column-by-column specifications for all 14 tables are maintained in [docs/database_schema.md](database_schema.md) and codified authoritatively in [database/schema.sql](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/database/schema.sql) and `database/migrations/001`–`006`:
- **Events <-> Attendees:** `attendees.event_id` references `events.id` (`ON DELETE RESTRICT`).
- **Events <-> FAQs:** `faq_entries.event_id` references `events.id` (`ON DELETE CASCADE`); only rows where `is_approved = TRUE AND is_active = TRUE` enter retrieval.
- **Attendees / Analyses <-> Special Requests:** `special_requests.attendee_id` (`SET NULL`), `special_requests.analysis_id` (`SET NULL`), `special_requests.assigned_staff_id` (`SET NULL`), `special_requests.reviewed_by` (`SET NULL`). Preserves `original_request_text`, `request_reference` (`REQ-00001+`), and `idempotency_key`.
- **Events / Attendees <-> Escalations:** `escalations.event_id` (`RESTRICT`), `escalations.attendee_id` (`SET NULL`), `escalations.assigned_to` (`SET NULL`). Tracks `escalation_reference` (`ESC-00001+`), `session_id`, `question_category`, and `idempotency_key`.
- **Polymorphic Staff Notes & Audit History:** `staff_internal_notes` and `request_activity_history` index `(entity_type, entity_id)` where `entity_type IN ('SPECIAL_REQUEST', 'ESCALATION')`, linking `author_admin_id` / `actor_admin_id` to `admin_users.id`.
- **Outbox Notifications & Attempts:** `notification_logs` stores optional links to `attendee_id`, `request_id`, and `escalation_id` (`ON DELETE SET NULL`), plus `delivery_status`, `retry_count`, `max_retries`, `next_retry_at`, and `notification_attempts` (`ON DELETE CASCADE`).
