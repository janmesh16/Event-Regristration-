# Academic Viva Preparation Guide — Case Study No. 167

---

## A. Project Introduction
- **Title:** AI-Powered Event Registration Assistant (`EventFlow`)
- **Problem Statement:** *An event organizer receives registrations and attendee questions. Create an automation that validates registration data, answers routine questions from approved event information, and routes special requests.*
- **Solution:** Combines a React + Vite portal, Flask REST API, MySQL InnoDB database, grounded LLM services (FAQ Q&A, intent classification, requirement extraction), special-request/escalation workflows, and a transactional notification outbox.

## B. System Architecture
React (`:5173`) communicates over JSON + `HttpOnly` cookie sessions (`X-CSRF-Token` on mutations) with Flask (`:5001`), which delegates transactional state to MySQL (`:3306`, 14 InnoDB tables), optional LLM JSON calls to Gemini/OpenAI via `httpx`, and email notifications to `SmtpEmailProvider` or `TestAdapterEmailProvider`.

## C. AI & Prompt Engineering
- Role: Natural-language understanding (paraphrased FAQ Q&A, 7-category intent classification, verbatim-grounded requirement extraction).
- Guardrails: `<approved_faq_context>` & `<attendee_message>` XML delimiters, explicit prohibition on inventing facts or approving requests, JSON-only responses, backend enum/source (`faq_id`)/`evidence_text` verification, and pre-LLM privacy regex filtering.

## D. Deterministic Programming
- Validation (`registration_schema.py`), email normalization (`strip().lower()`), duplicate checking, seat capacity locking (`SELECT ... FOR UPDATE`), MySQL `UNIQUE` & `CHECK` constraints, deadlock `1213` retries, and `idempotency_key` deduplication are 100% deterministic in Flask + MySQL.

## E. Database Design
- 14 `InnoDB` tables (`events`, `attendees`, `admin_users`, `admin_sessions`, `faq_entries`, `assistant_turns`, `requirement_analyses`, `special_requests`, `escalations`, `request_activity_history`, `staff_internal_notes`, `staff_internal_alerts`, `notification_logs`, `notification_attempts`) with PK, FK, UNIQUE, CHECK, and composite triage indexes.

## F. Request Management
- Validated requirements route into `special_requests` (`REQ-*`, status `UNASSIGNED` or `PENDING_REVIEW`, never auto-approved); unanswered grounded queries create `escalations` (`ESC-*`). Coordinators assign staff, staff transition statuses across enforced state maps (`409` on invalid jumps), add internal notes, and leave immutable audit trails.

## G. Security & Privacy
- Argon2id password hashing, SHA-256 hashed session tokens in `admin_sessions`, CSRF headers, `EVENT_STAFF` `assigned_event_id` scoping, masked emails in notification logs, Jinja2 HTML autoescaping, SMTP CRLF header-injection blocking, and strict exclusion of internal notes/PII from public routes.

## H. Testing
- Unit, integration, MySQL concurrency (`ThreadPoolExecutor`), security, responsive viewport (`1440/1280/768/375`), and E2E tests (`68` Pytest + `19` Vitest). Clear separation between real MySQL/Flask tests vs. mocked LLM (`AI_API_KEY` absent) & `TestAdapterEmailProvider` (`MAIL_PROVIDER` unset).

## I. Limitations
- External LLM & live SMTP require API/mail configuration at runtime; in-memory sliding-window rate limiter assumes single-process backend; Chrome DevTools visual screenshots were `NOT RUN`.

## J. Future Improvements
- Distributed Redis rate limiting, asynchronous Celery/RQ queue workers, email webhook bounce reconciliation, SMS/WhatsApp adapters, and multi-event public directory UI.

---

## 32 Technical Viva Questions & Answers

1. **What problem does your project solve?** It automates event registration validation, duplicate/capacity enforcement, grounded attendee FAQ answering, requirement extraction, staff request routing, unanswered-question escalation, and confirmation emails in one integrated platform.
2. **Why did you use AI?** Attendees write free-form questions and unstructured special-requirement notes (paraphrases, combined questions + accommodations) that rigid keyword rules alone fail to classify and extract accurately.
3. **Why not use normal programming for everything — or AI for everything?** Deterministic rules (required fields, email uniqueness, seat counts) require 100% exactness and ACID guarantees, whereas natural-language understanding benefits from LLMs validated by backend schemas.
4. **What is a Large Language Model (LLM)?** A deep-learning transformer trained on large text corpora to interpret and generate structured or natural language given system and user prompts (`gemini-2.5-flash` / OpenAI configurable in `llm_service.py`).
5. **What is prompt engineering?** Designing structured system instructions, closed taxonomies, context delimiters, and output JSON schemas (`backend/app/prompts/`) to control model behavior reliably.
6. **What is grounded FAQ answering?** Restricting the LLM exclusively to organizer-approved, active FAQ rows retrieved for that specific `event_id` and verifying every cited `faq_id` exists in that retrieved set.
7. **What is hallucination and how do you prevent it?** Hallucination occurs when an LLM invents unverified dates, venues, or policies. We prevent it via `temperature=0.0`, strict system prompt constraints, pre-retrieval filtering, `faq_id` validation, and verbatim `evidence_text` checks.
8. **How does requirement extraction work?** `requirement_extraction_service.py` short-circuits explicit negative phrases, calls the LLM for explicit needs across 9 categories, verifies `evidence_text` appears verbatim in the attendee message, and routes `COMPLETED` outputs to `special_requests`.
9. **How does question classification work?** `question_classification_service.py` classifies messages into 7 closed intents (`event_faq`, `registration_support`, `accessibility_information`, `special_accommodation_request`, `other_event_question`, `out_of_scope`, `unclear`) plus `secondary_intents` for multi-intent queries.
10. **Why use structured JSON?** JSON enables deterministic backend parsing, type/enum verification, and safe programmatic rejection of malformed AI outputs without trusting free-form prose.
11. **How do you prevent duplicate registrations?** Email addresses are normalized (`strip().lower()`), checked inside the registration transaction, and enforced at the database layer via `UNIQUE KEY uq_attendees_event_email (event_id, normalized_email)`.
12. **How do you ensure event capacity is not exceeded?** `EventModel.lock_event_for_registration` locks the `events` row with `SELECT ... FOR UPDATE`, checks `confirmed_count < max_capacity`, increments atomically, and enforces `CHECK (confirmed_count <= max_capacity)`.
13. **What is a database transaction?** An atomic unit of work (`BEGIN`, `COMMIT`, `ROLLBACK` via `db_transaction`) ensuring partial failures (like a counter error) never leave orphaned attendee rows.
14. **How do you manage concurrent registrations?** InnoDB `FOR UPDATE` row locking serializes competing seats (`[201, 409]` in our 2-client test), and `register_attendee` retries transient MySQL deadlocks (`1213`) up to twice cleanly.
15. **How are unanswered questions escalated?** When retrieved FAQs cannot answer or the validated LLM output sets `requires_escalation=true` + `answer_status='unanswered'` (with `trusted_ai_output=True`), `route_escalation_from_chat` creates an idempotent `escalations` row, alert, and coordinator notification.
16. **How do you protect attendee information?** Public routes expose zero attendee lists; chatbot privacy probes are refused pre-LLM; `staff_internal_notes` never reach public APIs or emails; and admin notification endpoints mask recipient emails (`ma***@example.com`).
17. **What happens when the AI service is unavailable?** Registration still commits (`201 CONFIRMED`) and records `analysis_status='FAILED'` for later admin retry (`POST /api/admin/analyses/<id>/retry`). Chat returns HTTP `503 AI_SERVICE_UNAVAILABLE` cleanly.
18. **What happens when the email provider is unavailable?** Registration remains `CONFIRMED`, the `notification_logs` outbox records transient `retry_scheduled` or terminal `failed` with sanitized error codes, and coordinators can retry via `/admin/notifications`.
19. **Why distinguish `accessibility_information` from `special_accommodation_request`?** Asking *"Does the venue have ramps?"* needs a factual FAQ answer, whereas *"I need wheelchair assistance"* needs an actionable `special_requests` ticket in the staff queue.
20. **How do you prevent AI from auto-approving accommodations?** Prompts explicitly forbid approval claims, `route_special_requests_from_analysis` hardcodes initial status to `UNASSIGNED`/`PENDING_REVIEW`, and attendee acknowledgement templates state approval is not automatic.
21. **How do you stop prompt injection?** User text is wrapped in `<attendee_message>` delimiters, privacy/secret regex checks run before the LLM, and backend validators reject any `faq_id` or category outside approved enums.
22. **How does `faq_retrieval_service.py` work without a vector database?** It uses stopword filtering, domain synonym expansion (`SYNONYM_GROUPS`), and keyword overlap scoring against SQL-filtered approved/active FAQs (`top_k = 5`), keeping retrieval transparent and dependency-light.
23. **How is admin authentication secured?** Passwords use Argon2id (`argon2-cffi`); login creates a random session token whose SHA-256 hash lives in `admin_sessions`, delivered via `HttpOnly` cookie alongside an in-memory `X-CSRF-Token`.
24. **How does `EVENT_STAFF` differ from `COORDINATOR`?** `EVENT_STAFF` accounts carry `assigned_event_id` and can view/update/note requests only for that event (`403` otherwise), while `COORDINATOR`/`SUPER_ADMIN` manage escalations, assignments, FAQs, and notification retries.
25. **How are invalid request status transitions blocked?** `SPECIAL_REQUEST_TRANSITIONS` and `ESCALATION_TRANSITIONS` whitelist legal next states; illegal jumps (e.g., `RESOLVED -> UNASSIGNED`) raise `409 INVALID_STATUS_TRANSITION`.
26. **How do you guarantee notifications are never sent twice?** Each business event derives a deterministic SHA-256 `idempotency_key` enforced by MySQL `UNIQUE KEY uq_notif_idempotency`, and dispatchers lock rows with `SELECT ... FOR UPDATE` (`claim_for_processing`).
27. **How are transient vs. permanent email errors handled?** Socket timeouts and 4xx SMTP responses schedule exponential backoff (`retry_scheduled`), while invalid addresses, header injection, auth failures, and 5xx errors fail immediately (`failed`) up to `max_retries`.
28. **How do you prevent XSS and email header injection?** Jinja2 HTML templates use `autoescape=True`, and `sanitize_header_text` rejects `\r`, `\n`, and null bytes (`HEADER_INJECTION_BLOCKED`).
29. **Why change the local dev Flask port to `5001`?** Phase 9 verification revealed macOS ControlCenter (AirPlay Receiver) listens on port `5000`, intercepting `localhost:5000` calls with `403`. Port `5001` avoids that conflict cleanly.
30. **What is the difference between mocked and real provider tests in your suite?** Database locking, SQL constraints, Flask APIs, and React rendering ran against real MySQL/code, whereas LLM calls (`AI_API_KEY` absent) and SMTP delivery (`MAIL_PROVIDER` unset) used deterministic mocks / `TestAdapterEmailProvider`.
31. **How can an administrator recover a failed AI extraction after fixing API credentials?** By calling `POST /api/admin/analyses/<analysis_id>/retry`, which re-runs extraction and idempotently routes newly uncovered requirements without creating duplicates.
32. **Why keep `request_activity_history` and `notification_attempts` tables?** They provide immutable auditability showing exactly who created, assigned, updated, or attempted delivery for every request, escalation, and notification.
