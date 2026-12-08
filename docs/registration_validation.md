# Registration Validation Engine — Phase 3 Technical Specification

**Project:** AI-Powered Event Registration Assistant (Case Study No. 167)  
**Scope:** Deterministic Backend Registration Validation, Duplicate Prevention, Capacity Control, and Frontend Integration  

---

## 1. Registration Processing Workflow

1. **HTTP Request Intake (`backend/app/routes/registration_routes.py`):**
   - `POST /api/registrations` verifies `Content-Type: application/json` and parses JSON safely (`INVALID_JSON` -> `400` if malformed).
2. **Schema & Allowlist Validation (`backend/app/schemas/registration_schema.py`):**
   - Rejects non-object bodies and any unapproved keys (preventing mass assignment such as injecting `registration_status`, `id`, or admin fields).
   - Resolves optional backward-compatible aliases (`college` -> `organization`, `contact_number` -> `phone`, `special_requirements` -> `accommodation_notes`).
   - Validates mandatory and optional fields before any database connection is opened.
3. **Transactional Registration Execution (`backend/app/services/registration_service.py`):**
   - Opens an explicit MySQL InnoDB transaction (`START TRANSACTION` / `autocommit=False`).
   - Acquires an exclusive row lock on the target `events` row (`SELECT ... FOR UPDATE`).
   - Runs deterministic business checks: event availability, duplicate check, capacity check.
   - Inserts into `attendees` and atomically updates `events.confirmed_count` (and `status = 'FULL'` when capacity is reached).
   - Commits on success or rolls back cleanly on any failure.
4. **Structured Response:**
   - Returns HTTP `201 Created` with non-sensitive confirmation data (`registration_code`, `registration_status: "CONFIRMED"`, normalized `email`, `special_request_recorded`).

---

## 2. Mandatory & Optional Field Rules

| Field | Requirement | Validation Rules |
| :--- | :--- | :--- |
| `event_id` | **Mandatory** | Positive integer (`bool` rejected). |
| `full_name` | **Mandatory** | Non-empty, non-whitespace string (`2–150` chars after `.strip()`), no control characters. |
| `email` | **Mandatory** | Non-empty, valid email format, max `255` chars, normalized via `strip().lower()`. |
| `organization` (`college`) | Optional | String, max `150` chars after trim, no control characters. |
| `phone` (`contact_number`) | Optional | String, `7–30` chars matching `^[+\d][\d\s\-()]{5,28}\d$` when non-empty. |
| `ticket_type` | Optional | Enum `GENERAL` \| `STUDENT` \| `SPEAKER` (defaults to `GENERAL`). |
| `accommodation_notes` (`special_requirements`) | Optional | String, max `1000` chars after trim; stored verbatim in `attendees.notes_submitted`. |

---

## 3. Email Normalization & Duplicate Detection Strategy

1. **Canonical Normalization (`backend/app/utils/validators.py`):**
   - `normalize_email(email)` trims leading/trailing whitespace and converts to lowercase (`email.strip().lower()`).
   - Examples: `"  Rahul@Gmail.COM "` and `"rahul@gmail.com"` both normalize to `"rahul@gmail.com"`.
2. **Two-Layer Duplicate Prevention:**
   - **Application Check (inside locked transaction):** Queries `attendees` on `(event_id, normalized_email)` before inserting.
   - **Database-Level Constraint (`database/schema.sql`):** `UNIQUE KEY uq_attendees_event_email (event_id, normalized_email)` ensures MySQL itself rejects duplicate registrations for the same event even under concurrent requests (`IntegrityError 1062` mapped cleanly to `409 DUPLICATE_REGISTRATION`).
3. **Multi-Event Isolation:**
   - Uniqueness is scoped to `(event_id, normalized_email)`, so the same email address may register for different events.

---

## 4. Capacity Validation & Concurrency Strategy

1. **Pessimistic Row-Level Locking (`InnoDB`):**
   - `EventModel.lock_event_for_registration()` executes `SELECT ... FROM events WHERE id = %s FOR UPDATE`.
   - Concurrent registrations for the same event serialize cleanly at the row lock until the active transaction commits or rolls back.
2. **Capacity Verification:**
   - Checks event `status == 'OPEN'` and `NOW() <= registration_deadline` (when set).
   - Rejects `FULL` (`409 EVENT_CAPACITY_FULL`) and `DRAFT`/`CLOSED`/`CANCELLED` (`409 REGISTRATION_CLOSED`).
   - Compares both `events.confirmed_count < max_capacity` AND `COUNT(*) FROM attendees WHERE event_id = %s AND registration_status = 'CONFIRMED' < max_capacity`.
3. **Database Safeguards:**
   - `CHECK (max_capacity > 0)` and `CHECK (confirmed_count <= max_capacity)` at the MySQL level enforce non-negative remaining seats.
   - Atomic `UPDATE events SET confirmed_count = confirmed_count + 1, status = CASE WHEN confirmed_count + 1 >= max_capacity THEN 'FULL' ELSE status END WHERE id = %s AND confirmed_count < max_capacity`.

---

## 5. Error-Handling Approach

- All domain errors inherit from `AppError` and return a standardized JSON envelope (`success: false`, `error.code`, `error.message`, optional `details`/`fields`, `request_id`, `timestamp`).
- MySQL exceptions (`pymysql.Error`) and unexpected runtime errors are caught centrally in `backend/app/utils/errors.py`.
- Logs (`backend/app/utils/logging_utils.py`) omit attendee emails, names, phone numbers, accommodation notes, and DB credentials.
- SQL queries, stack traces, and table/constraint names are never exposed in HTTP responses.

---

## 6. Testing Scenarios Covered

Implemented in `backend/tests/` against the isolated `event_registration_test_db` MySQL database:
- **A. Required Field Validation:** Valid submission, missing `full_name`/`email`/`event_id`, empty/whitespace strings, invalid email format, malformed JSON, mass-assignment rejection, optional notes omitted/provided, and field aliases.
- **B. Duplicate Registration:** Fresh email accepted, exact duplicate rejected (`409`), mixed-case duplicate rejected (`409`), whitespace-padded duplicate rejected (`409`), and same email accepted on a different event.
- **C. Event Capacity:** Open capacity, last remaining seat (`max_capacity - 1` -> `FULL`), full event rejected, zero-seat event rejected, nonexistent event (`404`), `CLOSED`/`DRAFT` event (`409`).
- **D. Transaction & Concurrency:** Real concurrent threads competing for the last available seat (verifying exactly 1 succeeds and `confirmed_count` stays exact), concurrent duplicate email submissions (verifying 1 succeeds and no duplicate rows exist), and forced DB error rollback verification.

---

## 7. Known Limitations (Phase 3 Scope Boundaries)

- **No AI / Prompt Integration:** `notes_submitted` is stored as plain text; AI requirement extraction, classification, and FAQ answering belong to later phases.
- **No Automated Email Sending / Staff Alerts:** `acknowledgement_status` returns `"STORED"`; SMTP dispatch and coordinator notifications are deferred.
- **No Rate Limiting or Admin Dashboard Endpoints:** Public rate limiting and `/api/admin/*` endpoints are planned for later phases.
