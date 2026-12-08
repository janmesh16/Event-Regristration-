# Phase 8: Registration Acknowledgements and Automated Notifications

## 1. Notification Architecture
Phase 8 extends the EventFlow Flask + MySQL + React architecture with a database-backed transactional outbox (`notification_logs` + `notification_attempts`), a pluggable email provider abstraction (`backend/app/services/email_service.py`), Jinja2 HTML & plain-text email templates (`backend/app/templates/emails/`), a non-blocking dispatcher (`backend/app/services/notification_service.py`), and protected admin monitoring APIs + React UI (`/admin/notifications`).

## 2. Email Provider Configuration
Configured solely via backend environment variables in `backend/.env` (never exposed to React or version control):

```env
# Email Provider Configuration (Phase 8)
# Supported: disabled | smtp | test_adapter
MAIL_PROVIDER=smtp
MAIL_HOST=127.0.0.1
MAIL_PORT=1025
MAIL_USERNAME=
MAIL_PASSWORD=
MAIL_FROM_ADDRESS=noreply@eventflow.local
MAIL_FROM_NAME=EventFlow Organizing Team
MAIL_USE_TLS=false
MAIL_USE_SSL=false
MAIL_TIMEOUT_SECONDS=10
MAIL_MAX_RETRIES=3
MAIL_ASYNC_DISPATCH=true
ADMIN_APP_BASE_URL=http://127.0.0.1:5173
MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE=15
```

- **Local Development / Sandbox:** Point `MAIL_HOST=127.0.0.1` and `MAIL_PORT=1025` (with `MAIL_USE_TLS=false`) to **Mailpit** or configure `MAIL_PROVIDER=test_adapter` for non-external adapter testing.
- **Production SMTP:** Set `MAIL_PROVIDER=smtp`, `MAIL_USE_TLS=true`, `MAIL_PORT=587`, and inject `MAIL_USERNAME` / `MAIL_PASSWORD` from a secrets manager.

## 3. Registration Acknowledgement Workflow
1. Attendee submits `POST /api/registrations`.
2. Backend validates required fields, normalizes email, checks duplicate `(event_id, normalized_email)`, checks `events.confirmed_count < max_capacity`, inserts into `attendees`, and **commits** the MySQL transaction.
3. Only after commit, `notify_registration_confirmed(...)` loads the approved event row directly from `events` (never via LLM, never invented), renders `registration_confirmation.{html,txt}`, enqueues a `REGISTRATION_ACK` outbox record, and dispatches outside the registration transaction.
4. Incomplete, duplicate, capacity-rejected, or rolled-back registrations produce **zero** notifications.
5. Provider failures or timeouts never roll back a confirmed registration.

## 4. Special-Request Acknowledgement Workflow
When `route_special_requests_from_analysis` persists a validated `special_requests` row with `requester_email`:
- Enqueues `SPECIAL_REQUEST_RECEIVED` (`We Have Received Your Special Request – [Event Name]`).
- Clearly states the request was **received** for organizing team review—never claiming approval and never exposing medical details, internal AI extraction output, or internal staff notes.

## 5. Staff Notification Workflow
- **New Special Request (`STAFF_REQUEST_ALERT`):** Notifies authorized `EVENT_STAFF` scoped to `event_id` (or `COORDINATOR` / `SUPER_ADMIN` fallback if no event-specific staff exist) with reference ID, event name, category, priority, status, timestamp, and admin portal link. Cross-event staff never receive alerts outside their `assigned_event_id`.
- **Assignment / Reassignment (`REQUEST_ASSIGNED`):** Notifies the newly assigned authorized staff member/coordinator when a request or escalation is assigned or reassigned.
- **Status Updates (`REQUEST_STATUS_UPDATE`):** Sends accurate status terminology (`Request received`, `Request under review`, `Additional information required`, `Request resolved`, or `Request approved` strictly when staff explicitly saved `APPROVED`) to the attendee without leaking internal staff notes.

## 6. Escalation Notification Workflow
When `route_escalation_from_chat` creates a verified `escalations` record (`trusted_ai_output=True`), `notify_escalation_created` notifies authorized event coordinators (`COORDINATOR` / `SUPER_ADMIN`) with `escalation_reference`, `event_title`, `question_category`, `escalation_reason`, and admin portal link.

## 7. Email Template Management
Located in `backend/app/templates/emails/` with shared `_base.html`, responsive layout, paired `.html` + `.txt` versions, zero external scripts, and strict Jinja2 HTML autoescaping (`autoescape=True`) for `.html` templates:
- `registration_confirmation.{html,txt}`
- `special_request_acknowledgement.{html,txt}`
- `staff_special_request_alert.{html,txt}`
- `escalation_notification.{html,txt}`
- `request_assignment_notification.{html,txt}`
- `request_status_update.{html,txt}`

## 8. Notification Database Structure
Extended via Migration `006_phase8_notifications_outbox.sql`:
- `notification_logs`: `id`, `notification_reference` (`NTF-00001+`), `event_id`, `attendee_id`, `request_id`, `escalation_id`, `recipient_email`, `notification_type`, `channel`, `subject`, `template_name`, `payload_summary` (non-sensitive context only), `delivery_status` (`pending`, `processing`, `sent`, `failed`, `retry_scheduled`, `cancelled`), `provider_name`, `provider_message_id`, `idempotency_key` (`uq_notif_idempotency`), `retry_count`, `max_retries`, `next_retry_at`, `last_error_code`, `error_message`, `sent_at`, `last_attempt_at`, `created_at`, `updated_at`.
- `notification_attempts`: per-attempt audit history (`notification_id`, `attempt_number`, `provider_name`, `attempt_status`, `provider_message_id`, `error_code`, `error_message`, `attempted_at`).

## 9. Outbox / Dispatcher Architecture
Business commits enqueue `pending` rows into `notification_logs`. When `MAIL_ASYNC_DISPATCH=true`, a non-blocking worker thread immediately executes `dispatch_notification_by_id`, using `SELECT ... FOR UPDATE` inside `claim_for_processing` to transition `pending`/`retry_scheduled` -> `processing`, render templates, invoke `send_email_via_provider` outside DB locks, and record the outcome. Due `pending`/`retry_scheduled` rows survive restarts and can be swept via `process_due_notifications` or `POST /api/admin/notifications/process-due`.

## 10. Retry Strategy
- **Transient Errors** (`socket.timeout`, `TimeoutError`, `SMTPServerDisconnected`, `SMTPConnectError`, `OSError`, 4xx SMTP responses): classified as `retry_scheduled` with exponential backoff (`30s * 2^(retry_count - 1)`, capped at `3600s`) until `retry_count >= max_retries`, then terminal `failed`.
- **Permanent Errors** (`INVALID_RECIPIENT_EMAIL`, `HEADER_INJECTION_BLOCKED`, `SMTP_AUTH_FAILED`, `SMTP_RECIPIENT_REFUSED`, 5xx SMTP errors, `MAIL_PROVIDER_NOT_CONFIGURED`): immediately marked `failed` to avoid infinite retry loops.

## 11. Idempotency Strategy
- Durable SHA-256 `idempotency_key` with MySQL `UNIQUE KEY uq_notif_idempotency` guarantees at most one logical notification per event trigger (`REGISTRATION_ACK` per attendee registration, `SPECIAL_REQUEST_RECEIVED` per special request, `STAFF_REQUEST_ALERT` per request+staff, `ESCALATION_CREATED` per escalation+coordinator, `REQUEST_ASSIGNED` per assignment step).
- `claim_for_processing` enforces row-level locking (`FOR UPDATE`) so concurrent dispatch workers and manual retries never double-send an already-`sent` or `processing` notification.

## 12. Administrative Notification Monitoring
- Protected endpoints under `/api/admin/notifications*` (`GET /notifications`, `GET /notifications/summary`, `GET /notifications/<id>`, `POST /notifications/<id>/retry`, `POST /notifications/process-due`).
- React UI at `/admin/notifications` (`AdminNotificationsPage.jsx` + `NotificationDetailModal.jsx`) showing summary counts, masked recipient emails, filters, pagination, sanitized diagnostics, attempt history, and rate-limited manual retries.

## 13. Privacy & Security Rules
- SMTP credentials live solely in backend environment configuration and never appear in API payloads, React bundles, or logs.
- Recipient emails are masked (`ra***@example.com`) in admin monitoring responses.
- CRLF/null-byte header injection is blocked in `sanitize_header_text`.
- Internal `staff_internal_notes` and medical/sensitive details are excluded from attendee emails.
- Manual retries require `COORDINATOR`/`SUPER_ADMIN`, CSRF verification, and sliding-window rate limiting (`429 RATE_LIMIT_EXCEEDED`).

## 14. Testing Methodology
- Mocked / test-adapter deterministic backend tests in `backend/tests/test_phase8_notifications.py` covering registration confirmations, provider failure resilience, special-request/staff/escalation/assignment/status workflows, concurrency (`ThreadPoolExecutor`), retry backoff vs permanent error limits, RBAC, HTML escaping, and header-injection blocking.
- React Vitest suite in `frontend/src/__tests__/AdminNotificationsPage.test.jsx`.

## 15. Known Limitations
- External SMTP delivery requires configuring `MAIL_PROVIDER=smtp` and valid `MAIL_HOST`/`MAIL_PORT` credentials (or Mailpit).
- If an external SMTP server drops the network response *after* accepting `DATA` (post-send timeout), the outbox may record a transient failure; `provider_message_id` and `notification_attempts` provide audit traceability for reconciliation, while external SMTP servers themselves do not universally deduplicate retries.
