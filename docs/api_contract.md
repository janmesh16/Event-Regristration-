# REST API Contract

**Base URL:** `/api`  
**Format:** JSON (`Content-Type: application/json`)  
**Implementation Status (Phase 6):**  
- **Implemented:** `GET /api/health`, `GET /api/event-info`, `POST /api/registrations` (with post-commit requirement analysis), `POST /api/assistant/message` (with Phase 6 classification & extraction), `POST /api/admin/auth/login`, `POST /api/admin/auth/logout`, `GET /api/admin/auth/me`, `GET /api/admin/dashboard/summary`, `GET /api/admin/attendees`, `GET /api/admin/attendees/{attendee_id}`, `GET /api/admin/requests`, `GET /api/admin/faqs`, `POST /api/admin/faqs`, `PATCH /api/admin/faqs/{faq_id}`, `GET /api/admin/analyses`  
- **Planned (Phase 7):** `PATCH /api/admin/requests/{request_id}/status`, escalation ticket queues & staff notification workflows

---

## 1. Global Conventions

### 1.1 Standard Error Response Envelope
All `4xx` and `5xx` responses follow a consistent structure so the frontend can handle errors uniformly without exposing internals (`fields` and `details` are included on validation and duplicate errors):

```json
{
  "success": false,
  "error": {
    "code": "DUPLICATE_REGISTRATION",
    "message": "An attendee with this email address is already registered for this event.",
    "details": [
      {
        "field": "email",
        "issue": "Already registered for this event"
      }
    ],
    "fields": {
      "email": "Already registered for this event"
    }
  },
  "request_id": "req_9f82c1a4",
  "timestamp": "2026-12-07T01:10:00Z"
}
```

### 1.2 Authentication & RBAC *(Implemented in Phase 4)*
- **Public Endpoints:** Accessible without credentials; strictly prohibited from returning PII of other attendees.
- **Protected Admin Endpoints (`/api/admin/*`):** Authenticated via `HttpOnly`, `SameSite=Lax` session cookie (`eventflow_admin_session`) backed by `admin_sessions` in MySQL. State-changing admin requests (`POST /api/admin/auth/logout`) also require header `X-CSRF-Token` matching the active session. Permitted roles: `COORDINATOR`, `SUPER_ADMIN`.

---

## 2. Core Required Endpoints

### 2.1 `POST /api/registrations` *(Implemented in Phase 3)*
- **Purpose:** Register a new attendee for an event, validate mandatory fields, prevent duplicate registrations, enforce event capacity transactionally, capture optional accommodation notes (`notes_submitted`), and return a structured confirmation.
- **HTTP Method:** `POST`
- **Authentication:** Public (unauthenticated; strict field allowlisting rejects unknown/restricted keys such as `registration_status`)
- **Expected Request Body:**
```json
{
  "event_id": 1,
  "full_name": "Aarav Sharma",
  "email": "Aarav.Sharma@Example.com",
  "phone": "+91-9876543210",
  "organization": "Department of Computer Science",
  "ticket_type": "STUDENT",
  "accommodation_notes": "Requires wheelchair-accessible seating and vegetarian meals."
}
```
  - Mandatory fields: `event_id` (positive integer), `full_name` (2–150 non-whitespace chars), `email` (valid email format, normalized server-side via trim + lowercase).
  - Optional fields: `phone` (alias `contact_number`, 7–30 valid chars), `organization` (alias `college`, max 150 chars), `ticket_type` (`GENERAL` | `STUDENT` | `SPEAKER`, defaults to `GENERAL`), `accommodation_notes` (alias `special_requirements`, max 1000 chars, stored verbatim in `attendees.notes_submitted` without AI classification in Phase 3).
- **Expected Success Response (`201 Created`):**
```json
{
  "success": true,
  "message": "Registration completed successfully.",
  "data": {
    "registration_code": "REG-7C4E19",
    "event_id": 1,
    "event_title": "AI & Prompt Engineering Symposium 2026",
    "full_name": "Aarav Sharma",
    "email": "aarav.sharma@example.com",
    "registration_status": "CONFIRMED",
    "special_request_recorded": true,
    "special_request_notice": "Your special requirements note has been saved with your registration for coordinator review in a later phase.",
    "acknowledgement_status": "STORED",
    "registered_at": "2026-12-07T01:15:00"
  }
}
```
- **Possible Error Responses:**
  - `400 Bad Request` (`INVALID_JSON` / `VALIDATION_ERROR`): Malformed JSON, missing mandatory fields, whitespace-only mandatory fields, invalid email/field format, or unapproved fields.
  - `404 Not Found` (`EVENT_NOT_FOUND`): `event_id` does not exist.
  - `409 Conflict` (`DUPLICATE_REGISTRATION`): Normalized email already registered for `event_id`.
  - `409 Conflict` (`EVENT_CAPACITY_FULL` / `REGISTRATION_CLOSED`): Capacity reached, event status is not `OPEN`, or registration deadline has passed.
  - `500 Internal Server Error` (`INTERNAL_ERROR`): Transaction rolled back cleanly; generic safe error message without SQL or stack trace leakage.

---

### 2.2 `POST /api/assistant/message` *(Implemented in Phase 5)*
- **Purpose:** Answer an attendee's natural-language event question strictly from organizer-approved and active `faq_entries`, maintain bounded session context, detect unanswered queries (`requires_escalation: true`), and enforce privacy/prompt-injection guardrails.
- **HTTP Method:** `POST`
- **Authentication:** Public (rate-limited via `ASSISTANT_RATE_LIMIT_PER_MINUTE`; zero access to `attendees` database)
- **Expected Request Body:**
```json
{
  "event_id": 1,
  "session_id": "sess_a1b2c3d4e5f6g7h8",
  "message": "Will participants receive certificates?"
}
```
  - Mandatory fields: `event_id` (positive integer), `message` (1–1000 non-whitespace chars).
  - Optional field: `session_id` (8–64 alphanumeric/`_`/`-` chars; generated server-side if omitted).
- **Expected Success Response (`200 OK`):**
```json
{
  "success": true,
  "data": {
    "answer": "Yes. Digital certificates will be provided to checked-in attendees.",
    "answer_status": "answered",
    "requires_escalation": false,
    "sources": [
      {
        "faq_id": 4,
        "topic": "Certificates"
      }
    ],
    "session_id": "sess_a1b2c3d4e5f6g7h8"
  }
}
```
  - When approved FAQ information is unavailable, returns `"answer_status": "unanswered"`, `"requires_escalation": true`, and `"sources": []`.
- **Possible Error Responses:**
  - `400 Bad Request` (`INVALID_JSON` / `VALIDATION_ERROR`): Blank/oversized message, invalid `event_id`, or malformed JSON.
  - `404 Not Found` (`EVENT_NOT_FOUND`): Referenced event does not exist.
  - `429 Too Many Requests` (`RATE_LIMIT_EXCEEDED`): Local or upstream AI rate limit exceeded.
  - `503 Service Unavailable` (`AI_SERVICE_UNAVAILABLE`): Missing AI provider key, timeout, or upstream provider error.

---

### 2.3 `GET /api/event-info`
- **Purpose:** Retrieve public, approved event metadata, remaining seat availability summary (non-PII), and approved public FAQ entries for display on the registration page and assistant sidebar.
- **HTTP Method:** `GET`
- **Authentication:** Public
- **Query Parameters:** `event_id` (optional integer; defaults to active primary event if omitted).
- **Expected Success Response (`200 OK`):**
```json
{
  "success": true,
  "data": {
    "event": {
      "id": 1,
      "event_code": "AI-SYMP-2026",
      "title": "AI & Prompt Engineering Symposium 2026",
      "description": "Annual academic symposium covering applied LLMs and prompt architecture.",
      "start_time": "2026-12-20T09:30:00Z",
      "end_time": "2026-12-20T17:00:00Z",
      "timezone": "Asia/Kolkata",
      "venue_name": "Main Engineering Auditorium, Block C",
      "status": "OPEN",
      "max_capacity": 200,
      "seats_remaining": 42
    },
    "faqs": [
      {
        "id": 4,
        "category": "ACCESSIBILITY",
        "question": "Is the venue wheelchair accessible?",
        "answer": "Yes. Step-free elevator access is available via the North Lobby to Auditorium B."
      }
    ]
  }
}
```
- **Possible Error Responses:**
  - `400 Bad Request` (`INVALID_QUERY_PARAM`): Non-numeric `event_id`.
  - `404 Not Found` (`EVENT_NOT_FOUND`): No matching active event found.

---

### 2.4 `GET /api/admin/attendees` *(Implemented in Phase 4)*
- **Purpose:** Retrieve a paginated, searchable, filterable list of registered attendees for authorized event coordinators (omitting `notes_submitted` from the list payload).
- **HTTP Method:** `GET`
- **Authentication:** Required (`HttpOnly` admin session cookie, role: `COORDINATOR` or `SUPER_ADMIN`)
- **Query Parameters:**
  - `event_id` (optional positive integer)
  - `status` (`CONFIRMED` | `CANCELLED`, optional)
  - `search` (optional name, email, or `registration_code` substring, max 150 chars)
  - `date_from`, `date_to` (optional `YYYY-MM-DD` registration date filters)
  - `page` (default `1`), `limit` / `page_size` (default `20`, max `100`)
- **Expected Success Response (`200 OK`):**
```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": 101,
        "registration_code": "REG-7C4E19",
        "event_id": 1,
        "event_title": "AI & Prompt Engineering Symposium 2026",
        "full_name": "Aarav Sharma",
        "email": "aarav.sharma@example.com",
        "organization": "Department of Computer Science",
        "phone": "+91-9876543210",
        "ticket_type": "STUDENT",
        "registration_status": "CONFIRMED",
        "has_special_requirements": true,
        "registered_at": "2026-12-07T01:15:00"
      }
    ],
    "pagination": {
      "page": 1,
      "limit": 20,
      "page_size": 20,
      "total_items": 158,
      "total_pages": 8
    },
    "event_options": [
      {
        "id": 1,
        "title": "AI & Prompt Engineering Symposium 2026",
        "event_code": "AI-SYMP-2026"
      }
    ]
  }
}
```
- **Possible Error Responses:**
  - `401 Unauthorized` (`AUTH_REQUIRED` / `INVALID_SESSION`): Missing, revoked, or expired admin session cookie.
  - `403 Forbidden` (`INSUFFICIENT_ROLE` / `ACCOUNT_DISABLED`): Authenticated user lacks admin privileges or account is disabled.
  - `400 Bad Request` (`VALIDATION_ERROR`): Invalid pagination, date, status, or filter parameter.

### 2.4b `GET /api/admin/attendees/{attendee_id}` *(Implemented in Phase 4)*
- **Purpose:** Retrieve full authorized details for a single attendee, including restricted `special_requirements` (`notes_submitted`) and any `linked_special_requests`.
- **HTTP Method:** `GET`
- **Authentication:** Required (`HttpOnly` admin session cookie, role: `COORDINATOR` or `SUPER_ADMIN`)
- **Possible Error Responses:** `401` (`AUTH_REQUIRED` / `INVALID_SESSION`), `403` (`INSUFFICIENT_ROLE`), `404` (`ATTENDEE_NOT_FOUND`).

---

### 2.5 `GET /api/admin/requests` *(Implemented in Phase 4 — Read-Only)*
- **Purpose:** Retrieve special accommodation and accessibility records from `special_requests` for authorized coordinators.
- **HTTP Method:** `GET`
- **Authentication:** Required (`HttpOnly` admin session cookie, role: `COORDINATOR` or `SUPER_ADMIN`)
- **Query Parameters:** `event_id`, `status`, `request_type`, `page`, `limit` / `page_size`
- **Expected Success Response (`200 OK`):**
```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": 12,
        "event_id": 1,
        "attendee_id": 101,
        "attendee_name": "Aarav Sharma",
        "requester_email": "aarav.sharma@example.com",
        "request_type": "VISUAL_HEARING",
        "description": "Requested sign language interpretation.",
        "source_channel": "AI_CHAT",
        "priority": "HIGH",
        "status": "PENDING",
        "coordinator_notes": null,
        "created_at": "2026-12-07T01:20:00Z"
      }
    ],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 1,
      "total_pages": 1
    }
  }
}
```
- **Possible Error Responses:**
  - `401 Unauthorized` (`AUTH_REQUIRED` / `INVALID_TOKEN`)
  - `403 Forbidden` (`INSUFFICIENT_ROLE`)
  - `400 Bad Request` (`VALIDATION_ERROR`)

---

### 2.6 `PATCH /api/admin/requests/{request_id}/status`
- **Purpose:** Update the review status and optional coordinator notes of a special accommodation request.
- **HTTP Method:** `PATCH`
- **Authentication:** Required (`Bearer JWT`, role: `COORDINATOR` or `SUPER_ADMIN`)
- **Path Parameter:** `request_id` (integer)
- **Expected Request Body:**
```json
{
  "status": "APPROVED",
  "coordinator_notes": "Assigned ISL interpreter to Auditorium B front row."
}
```
  - Mandatory: `status` (must be one of `PENDING`, `IN_REVIEW`, `APPROVED`, `REJECTED`, `FULFILLED`; validated against allowed state transitions).
  - Optional: `coordinator_notes` (max 1000 chars).
- **Expected Success Response (`200 OK`):**
```json
{
  "success": true,
  "data": {
    "id": 12,
    "status": "APPROVED",
    "coordinator_notes": "Assigned ISL interpreter to Auditorium B front row.",
    "reviewed_by": 1,
    "reviewed_at": "2026-12-07T02:00:00Z"
  }
}
```
- **Possible Error Responses:**
  - `400 Bad Request` (`VALIDATION_ERROR`): Invalid status value or disallowed state transition.
  - `401 Unauthorized` (`AUTH_REQUIRED`)
  - `403 Forbidden` (`INSUFFICIENT_ROLE`)
  - `404 Not Found` (`REQUEST_NOT_FOUND`): `request_id` does not exist.

---

## 3. Recommended Additional Endpoints

To support a complete, operable academic prototype and admin dashboard in Phase 2+, the following endpoints are recommended:

| Method & Path | Purpose | Auth | Key Request / Response Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/health` | Liveness and database connectivity check | Public | Returns `200 OK` (`{"status":"ok","db":"connected"}`) or `503` if DB unreachable. |
| `POST /api/admin/auth/login` *(Implemented)* | Authenticate coordinator and set `HttpOnly` session cookie | Public | Body: `{email, password}`. Returns `{admin: {id, username, email, full_name, role}, csrf_token, expires_at}`. Errors: `400`, `401`, `403`. |
| `POST /api/admin/auth/logout` *(Implemented)* | Revoke active server-side session and clear cookie | Admin Cookie + `X-CSRF-Token` | Revokes session in `admin_sessions` and clears `eventflow_admin_session` cookie. |
| `GET /api/admin/auth/me` *(Implemented)* | Validate active session and return current admin + CSRF token | Admin Cookie | Returns `{admin, csrf_token}`. Errors: `401`, `403`. |
| `GET /api/admin/dashboard/summary` *(Implemented)* | Aggregate metrics for admin dashboard | Admin Cookie | Returns `{summary, events, recent_registrations, registration_trends}` calculated from MySQL. |
| `GET /api/admin/escalations` | List escalated unanswered questions | Admin JWT | Supports filtering by `status` (`OPEN`, `IN_PROGRESS`, `RESOLVED`, `DISMISSED`) and pagination. |
| `PATCH /api/admin/escalations/{escalation_id}/status` | Resolve or assign an escalation ticket | Admin JWT | Body: `{status, resolution_notes}`. Updates `resolved_at` and `assigned_to`. |
| `GET /api/admin/faqs` / `POST /api/admin/faqs` / `PATCH /api/admin/faqs/{faq_id}` *(Implemented)* | Manage approved & active FAQ entries | Admin Cookie (+ `X-CSRF-Token` on `POST`/`PATCH`) | Enables coordinators to add, edit, approve/unapprove, and activate/deactivate `faq_entries`. |
| `GET /api/admin/analyses` *(Implemented)* | Inspect stored AI requirement & classification analyses | Admin Cookie | Optional `event_id` & `analysis_status` (`PENDING`, `COMPLETED`, `FAILED`) filters. Restricted to authenticated admins. |
| `GET /api/admin/notifications` | Paginated, filtered notification outbox logs (masked emails) | `ALL_ADMIN_ROLES` (event-scoped) | Supports `event_id`, `notification_type`, `delivery_status`, `date_from`, `date_to`, `search`. |
| `GET /api/admin/notifications/summary` | Outbox aggregate counts (`total`, `pending`, `sent`, `failed`, `retry_scheduled`) | `ALL_ADMIN_ROLES` (event-scoped) | Scoped to `assigned_event_id` for `EVENT_STAFF`. |
| `GET /api/admin/notifications/<id>` | Notification detail + sanitized diagnostics + `notification_attempts` | `ALL_ADMIN_ROLES` (event-scoped) | Never returns SMTP passwords, raw tracebacks, or unmasked PII. |
| `POST /api/admin/notifications/<id>/retry` | Safe manual retry for eligible non-sent notification | `COORDINATOR`, `SUPER_ADMIN` + CSRF + Rate Limit | Rejects `sent`/`cancelled`/maxed-out rows with `409 NOTIFICATION_RETRY_NOT_ALLOWED`. |
| `POST /api/admin/notifications/process-due` | Sweep due `pending`/`retry_scheduled` outbox items | `COORDINATOR`, `SUPER_ADMIN` + CSRF + Rate Limit | Atomically claims rows via `FOR UPDATE`. |
| `GET /api/admin/requests` | Paginated, filtered special requests list | Admin Session (`ALL_ADMIN_ROLES`, scoped for `EVENT_STAFF`) | Supports `event_id`, `status`, `request_type`, `priority`, `assigned_staff_id`, `search`. |
| `GET /api/admin/requests/<id>` | Special request detail + internal notes + history | Admin Session (`ALL_ADMIN_ROLES`, event-scoped) | Never exposed publicly. |
| `PATCH /api/admin/requests/<id>/assign` | Assign/reassign staff member (`ASSIGNED`) | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Rejects inactive or other-event staff (`400`). |
| `PATCH /api/admin/requests/<id>/status` | Transition special request status (`409` on invalid) | `ALL_ADMIN_ROLES` + CSRF (event-scoped) | Logs `STATUS_CHANGED` and optional internal note. |
| `POST /api/admin/requests/<id>/notes` | Append staff-only internal note | `ALL_ADMIN_ROLES` + CSRF (event-scoped) | Recorded in `staff_internal_notes` + `request_activity_history`. |
| `GET /api/admin/requests/<id>/history` | Fetch immutable request audit timeline | `ALL_ADMIN_ROLES` (event-scoped) | Returns ordered history entries. |
| `GET /api/admin/escalations` | Paginated, filtered unanswered question escalations | `COORDINATOR`, `SUPER_ADMIN` | `EVENT_STAFF` receives `403 INSUFFICIENT_ROLE`. |
| `GET /api/admin/escalations/<id>` | Escalation detail + notes + history | `COORDINATOR`, `SUPER_ADMIN` | Returns full context (`session_id`, `user_question`, `escalation_reason`). |
| `PATCH /api/admin/escalations/<id>/assign` | Assign escalation to coordinator/staff | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Logs assignment + creates internal alert. |
| `PATCH /api/admin/escalations/<id>/status` | Transition escalation status (`409` on invalid) | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Sets `resolved_at` on `ANSWERED`/`RESOLVED`/`CLOSED`/`DISMISSED`. |
| `POST /api/admin/escalations/<id>/notes` | Add internal escalation note | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Never exposed on chat API. |
| `GET /api/admin/escalations/<id>/history` | Fetch escalation audit timeline | `COORDINATOR`, `SUPER_ADMIN` | Ordered `request_activity_history` entries. |
| `GET /api/admin/staff` | List active assignable staff/coordinators | `ALL_ADMIN_ROLES` | Filtered by `assigned_event_id` when applicable. |
| `GET /api/admin/alerts` | List internal staff alerts + unread count | `ALL_ADMIN_ROLES` (event-scoped) | Reads `staff_internal_alerts`. |
| `PATCH /api/admin/alerts/<id>/read` | Mark an internal alert as read | `ALL_ADMIN_ROLES` + CSRF (event-scoped) | Marks `is_read = TRUE`. |
| `POST /api/admin/analyses/<id>/retry` | Retry `FAILED` requirement extraction | `COORDINATOR`, `SUPER_ADMIN` + CSRF | Re-runs extraction and idempotently routes requests. |
