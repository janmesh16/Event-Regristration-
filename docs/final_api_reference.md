# Final API Reference — Flask REST API

**Base URL (Local Development):** `http://127.0.0.1:5001`  
**Standard Error Envelope:**
```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-safe explanation",
    "details": [{"field": "email", "issue": "..."}],
    "fields": {"email": "..."}
  }
}
```

---

## A. Public Registration APIs

### 1. `GET /api/health`
- **Auth:** Public
- **Response (`200` / `503`):** `{"status": "ok", "db": "connected"}`

### 2. `GET /api/event-info`
- **Auth:** Public
- **Query Params:** optional positive int `event_id`
- **Validation:** Invalid `event_id` -> `400 INVALID_QUERY_PARAM`; missing event -> `404 EVENT_NOT_FOUND`.
- **Response (`200`):** `{"success": true, "data": {"event": {"id": 1, "event_code": "AI-SYMP-2026", "title": "...", "start_time": "...", "end_time": "...", "timezone": "...", "venue_name": "...", "status": "OPEN", "max_capacity": 200, "seats_remaining": 200}, "faqs": [...]}}`

### 3. `POST /api/registrations`
- **Auth:** Public
- **Request JSON:** `{"event_id": 1, "full_name": "Rahul Sharma", "email": "rahul@example.com", "ticket_type": "GENERAL", "phone": "...", "organization": "...", "special_requirements": "..."}` (rejects unapproved/mass-assignment fields like `registration_status`).
- **Validation & Codes:**
  - `201`: Registration committed, post-commit `REGISTRATION_ACK` enqueued, optional notes queued for `requirement_extraction_service`.
  - `400 VALIDATION_ERROR` / `INVALID_JSON`: Missing/whitespace/invalid fields or malformed JSON.
  - `404 EVENT_NOT_FOUND`: Event ID absent.
  - `409 DUPLICATE_REGISTRATION`: `(event_id, normalized_email)` exists.
  - `409 EVENT_CAPACITY_FULL` / `REGISTRATION_CLOSED`: Capacity full, deadline passed, or status not `OPEN`.

---

## B. Public AI Assistant APIs

### 1. `POST /api/assistant/message`
- **Auth:** Public (Rate-limited: `ASSISTANT_RATE_LIMIT_PER_MINUTE`, `429 RATE_LIMIT_EXCEEDED`)
- **Request JSON:** `{"event_id": 1, "message": "Where is the venue?", "session_id": "sess-12345678"}`
- **Response (`200`):** `{"success": true, "data": {"answer": "...", "answer_status": "answered" | "unanswered", "requires_escalation": true | false, "sources": [{"faq_id": 2, "topic": "..."}], "classification": "event_faq", "clarification_needed": false, "session_id": "..."}}`
- **Error Codes:** `400 VALIDATION_ERROR`, `404 EVENT_NOT_FOUND`, `429 RATE_LIMIT_EXCEEDED`, `503 AI_SERVICE_UNAVAILABLE`.

---

## C. Administrator Authentication APIs
Uses `HttpOnly` session cookie (`eventflow_admin_session`) + `X-CSRF-Token` header for `POST`/`PATCH`.

### 1. `POST /api/admin/auth/login`
- **Request:** `{"email": "...", "password": "..."}` -> `200` sets cookie + returns `{"admin": {...}, "csrf_token": "...", "expires_at": "..."}`; `401 INVALID_CREDENTIALS`; `403 ACCOUNT_DISABLED`.

### 2. `GET /api/admin/auth/me`
- **Auth:** `ALL_ADMIN_ROLES` (`COORDINATOR`, `SUPER_ADMIN`, `EVENT_STAFF`) -> `200` current admin + active `csrf_token`; `401 AUTH_REQUIRED`.

### 3. `POST /api/admin/auth/logout`
- **Auth:** `ALL_ADMIN_ROLES` + CSRF -> `200` revokes session & clears cookie.

---

## D. Attendee & FAQ Management APIs

### 1. `GET /api/admin/dashboard/summary`
- **Auth:** `ALL_ADMIN_ROLES` (event-scoped if `assigned_event_id` set) -> `200` KPI summary (`total_registrations`, `total_events`, `total_capacity`, `available_seats`, `pending_special_requests`, `total_special_requests`, `unassigned_requests`, `in_progress_requests`, `resolved_requests`, `total_escalations`, `open_escalations`, `unread_alerts`), `events`, `recent_registrations`, `registration_trends`.

### 2. `GET /api/admin/attendees` & `GET /api/admin/attendees/<attendee_id>`
- **Auth:** `COORDINATOR`, `SUPER_ADMIN` (`EVENT_STAFF` gets `403 INSUFFICIENT_ROLE`)
- **Query (`GET /attendees`):** `page`, `limit`, `search`, `event_id`, `status` (`CONFIRMED`/`CANCELLED`), `date_from`, `date_to`.
- **Codes:** `200`, `400 VALIDATION_ERROR`, `404 ATTENDEE_NOT_FOUND`.

### 3. `GET /api/admin/faqs`, `POST /api/admin/faqs`, `PATCH /api/admin/faqs/<faq_id>`
- **Auth:** `COORDINATOR`, `SUPER_ADMIN` (+ CSRF for `POST`/`PATCH`) -> `200`/`201`, `404 FAQ_NOT_FOUND`.

### 4. `GET /api/admin/analyses` & `POST /api/admin/analyses/<analysis_id>/retry`
- **Auth:** `COORDINATOR`, `SUPER_ADMIN` (+ CSRF on retry) -> `200`, `404 ANALYSIS_NOT_FOUND`.

---

## E. Special Request Management APIs
All endpoints enforce `assert_event_access` (`403 EVENT_SCOPE_FORBIDDEN` for out-of-scope `EVENT_STAFF`).

| Method & Path | Auth | Purpose & Key Codes |
| :--- | :--- | :--- |
| `GET /api/admin/requests` | `ALL_ADMIN_ROLES` | Paginated filterable queue (`event_id`, `status`, `request_type`, `priority`, `assigned_staff_id`, `search`) (`200`). |
| `GET /api/admin/requests/<id>` | `ALL_ADMIN_ROLES` | Detail + `internal_notes` + `activity_history` (`200`, `404 REQUEST_NOT_FOUND`). |
| `PATCH /api/admin/requests/<id>/assign` | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Assign/reassign `assigned_staff_id` (`200`, `400`, `403`, `404`). |
| `PATCH /api/admin/requests/<id>/status` | `ALL_ADMIN_ROLES` + CSRF | Transition `status` with optional `notes` (`200`, `409 INVALID_STATUS_TRANSITION`). |
| `POST /api/admin/requests/<id>/notes` | `ALL_ADMIN_ROLES` + CSRF | Add `note_text` to `staff_internal_notes` (`201`). |
| `GET /api/admin/requests/<id>/history` | `ALL_ADMIN_ROLES` | Ordered `request_activity_history` (`200`). |
| `GET /api/admin/staff` | `ALL_ADMIN_ROLES` | Active assignable staff list (`200`). |
| `GET /api/admin/alerts` / `PATCH /api/admin/alerts/<id>/read` | `ALL_ADMIN_ROLES` (+ CSRF on PATCH) | List internal alerts & mark read (`200`). |

---

## F. Escalation Management APIs
Restricted to `COORDINATOR` and `SUPER_ADMIN` (`EVENT_STAFF` receives `403 INSUFFICIENT_ROLE`).

- `GET /api/admin/escalations` (`page`, `limit`, `event_id`, `status`, `question_category`, `assigned_to`, `search`)
- `GET /api/admin/escalations/<escalation_id>`
- `PATCH /api/admin/escalations/<escalation_id>/assign` (+ CSRF)
- `PATCH /api/admin/escalations/<escalation_id>/status` (+ CSRF, `409 INVALID_STATUS_TRANSITION`)
- `POST /api/admin/escalations/<escalation_id>/notes` (+ CSRF)
- `GET /api/admin/escalations/<escalation_id>/history`

---

## G. Notification Management APIs

| Method & Path | Auth | Purpose & Key Codes |
| :--- | :--- | :--- |
| `GET /api/admin/notifications` | `ALL_ADMIN_ROLES` (event-scoped) | Paginated outbox logs (`notification_type`, `delivery_status`, `date_from`, `date_to`, `search`) with `recipient_masked` (`200`). |
| `GET /api/admin/notifications/summary` | `ALL_ADMIN_ROLES` (event-scoped) | Counts: `total`, `pending`, `sent`, `failed`, `retry_scheduled`, `cancelled` (`200`). |
| `GET /api/admin/notifications/<id>` | `ALL_ADMIN_ROLES` (event-scoped) | Notification detail, sanitized error diagnostic & `attempts` list (`200`, `404 NOTIFICATION_NOT_FOUND`). |
| `POST /api/admin/notifications/<id>/retry` | `COORDINATOR`, `SUPER_ADMIN` + CSRF + Rate Limit | Manual retry for eligible failed/pending rows (`200`, `409 NOTIFICATION_RETRY_NOT_ALLOWED`, `429 RATE_LIMIT_EXCEEDED`). |
| `POST /api/admin/notifications/process-due` | `COORDINATOR`, `SUPER_ADMIN` + CSRF + Rate Limit | Processes due `pending`/`retry_scheduled` rows (`200`). |
