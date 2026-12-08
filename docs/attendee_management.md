# Attendee Management & Administrative Portal — Phase 4 Specification

**Project:** AI-Powered Event Registration Assistant (Case Study No. 167)  
**Scope:** Administrator Authentication, Dashboard Metrics, Attendee Directory, Search/Filter/Pagination, and Privacy Controls  

---

## 1. Administrator Authentication Architecture

- **Password Hashing:** `admin_users.password_hash` uses **Argon2id** (`argon2-cffi`). Plaintext passwords are never stored, logged, or returned.
- **Bootstrap Initialization:** No public administrator registration HTTP endpoint exists. Initial administrator accounts are created via [bootstrap_admin.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/scripts/bootstrap_admin.py) using environment variables or interactive CLI input.
- **HttpOnly Session Cookies:** On valid `POST /api/admin/auth/login`, the backend generates a 256-bit random session token, stores its SHA-256 hash in `admin_sessions`, and sets an `HttpOnly`, `SameSite=Lax` cookie (`eventflow_admin_session`). Sensitive session tokens are never stored in `localStorage` or `sessionStorage`.
- **CSRF Protection:** Each session binds a random `csrf_token` stored in `admin_sessions.csrf_token`. React retains the CSRF token solely in JavaScript memory and sends it via `X-CSRF-Token` on state-changing admin requests (`POST /api/admin/auth/logout`), verified server-side with `secrets.compare_digest`.
- **Expiration & Server-Side Logout:** Every protected request checks `revoked_at IS NULL AND expires_at > UTC_TIMESTAMP()`. `POST /api/admin/auth/logout` revokes the session in MySQL immediately and deletes the cookie.

---

## 2. Dashboard Functionality

`GET /api/admin/dashboard/summary` returns real-time MySQL aggregations (zero hardcoded or simulated metrics):
- **Total Registrations:** `COUNT(*)` of `CONFIRMED` attendees in `attendees`.
- **Event Capacity:** `SUM(max_capacity)` across non-cancelled `events`.
- **Available Seats:** `SUM(GREATEST(0, max_capacity - confirmed_count))` across non-cancelled `events`.
- **Total Events:** `COUNT(*)` of rows in `events`.
- **Pending Special Requests:** `COUNT(*)` of `PENDING` rows in `special_requests`.
- **Additional Panels:** Per-event capacity table (`events_overview`), 8 most recent registrations (`recent_registrations`, excluding `notes_submitted`), and 14-day daily confirmed registration counts (`registration_trends`).

---

## 3. Attendee Management Workflow

1. Organizer signs in at `/admin/login` and lands on `/admin/dashboard`.
2. Organizer navigates via the sidebar (`AdminSidebar`) or `"Manage Attendees"` button to `/admin/attendees`.
3. `AttendeeManagementPage` fetches page 1 from `GET /api/admin/attendees` (`limit=20`).
4. The main table (`AttendeeTable`) shows `registration_code`, `full_name`, `email`, `organization`, `phone`, `event_title`, `registered_at`, and `registration_status` — intentionally omitting `notes_submitted`.
5. Clicking `"View Details"` calls `GET /api/admin/attendees/{attendee_id}` and opens an accessible native `<dialog>` (`AttendeeDetails`) displaying the authorized single-attendee record and restricted special requirements.

---

## 4. Search and Filtering Implementation

Handled strictly on the Flask backend via parameterized SQL `WHERE` clauses (`backend/app/models/admin_queries.py`):
- **Search (`search`):** Case-insensitive escaped `LIKE` query across `full_name`, `normalized_email`, and `registration_code`.
- **Event Filter (`event_id`):** Filters `a.event_id = %s`.
- **Status Filter (`status`):** Filters `a.registration_status = %s` (`CONFIRMED` | `CANCELLED`).
- **Date Range (`date_from`, `date_to`):** Validated `YYYY-MM-DD` bounds filtering `a.registered_at`.
- **Reset:** `"Reset Filters"` clears all filter inputs and reloads page 1.

---

## 5. Pagination Strategy

- Query parameters `page` (default `1`, min `1`) and `limit` (default `20`, capped at `MAX_PAGE_LIMIT = 100`).
- Executes a parameterized `SELECT COUNT(*)` matching the active filters followed by `LIMIT %s OFFSET %s` (`ORDER BY a.registered_at DESC, a.id DESC`), avoiding loading the full `attendees` table into Python or browser memory.
- Returns `pagination: { page, limit, page_size, total_items, total_pages }`.

---

## 6. Database Query Strategy

- Dedicated query module [admin_queries.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/models/admin_queries.py) uses `INNER JOIN` / `LEFT JOIN` and `GROUP BY` aggregations without N+1 loops.
- Migration [002_admin_sessions_and_indexes.sql](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/database/migrations/002_admin_sessions_and_indexes.sql) adds `idx_attendees_norm_email` and `idx_attendees_reg_at` alongside existing `uq_attendees_reg_code`, `idx_attendees_event_status`, and `idx_attendees_name`.

---

## 7. Privacy Controls

- All `/api/admin/*` endpoints require `@require_admin()` (cookie lookup + MySQL session validation + `is_active` + `role` RBAC check).
- Public endpoints (`GET /api/event-info`, `POST /api/registrations`) never return attendee lists or expose other registrants' records.
- `notes_submitted` (special accommodation details) is omitted from `GET /api/admin/attendees` and `GET /api/admin/dashboard/summary`, and exposed only on `GET /api/admin/attendees/{attendee_id}`.
- Application logs exclude passwords, session tokens, CSRF tokens, emails, and accommodation text.

---

## 8. Implemented Phase 4 Endpoints

- `POST /api/admin/auth/login`
- `POST /api/admin/auth/logout`
- `GET /api/admin/auth/me`
- `GET /api/admin/dashboard/summary`
- `GET /api/admin/attendees`
- `GET /api/admin/attendees/{attendee_id}`
- `GET /api/admin/requests`

*(Full request/response contracts are documented in [api_contract.md](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/docs/api_contract.md).)*

---

## 9. Testing Scenarios Covered

- **Backend MySQL suite (`backend/tests/test_admin_management.py`):** Valid/invalid login, unauthenticated rejection across all admin endpoints, CSRF enforcement + post-logout session revocation, expired session rejection, empty & populated dashboard metrics, search by name/email/registration code, event & status filtering, pagination, restricted detail access, and end-to-end public-to-admin registration verification.
- **Frontend suite (`frontend/src/__tests__/AdminPortal.test.jsx`):** Protected route redirect to login, authenticated dashboard rendering, attendee table hiding special requirements until detail modal open.

---

## 10. Known Limitations (Phase 4 Boundaries)

- AI FAQ assistant, LLM integration, AI special-request extraction, automated email notifications, and admin status mutation (`PATCH /api/admin/requests/{id}/status`) are intentionally not implemented in Phase 4.
- Attendee records cannot be deleted through the admin interface.
- **Phase 7 Requests & Escalations Workspace:** The React admin portal includes `/admin/requests` (`RequestsEscalationsPage` + `RequestDetailModal`) and `/admin/dashboard` KPI counts for managing routed special requests, unanswered question escalations, staff assignment/reassignment, validated status transitions, internal staff notes, activity audit history, and unread internal staff alerts. `EVENT_STAFF` users are restricted to their `assigned_event_id` and cannot reassign requests or manage coordinator escalations.
- **Phase 8 Notification Monitoring Workspace:** The React admin portal includes `/admin/notifications` (`AdminNotificationsPage` + `NotificationDetailModal`) displaying delivery metrics, masked recipient records, filters, attempt audit history, sanitized failure diagnostics, and coordinator/admin manual retry controls.
