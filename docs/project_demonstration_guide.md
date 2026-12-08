# Academic Project Demonstration Guide (Steps 1–18)

Follow this practical walkthrough during viva/evaluation. Start both servers before Step 3:
- **Backend:** `backend/.venv/bin/python backend/run.py` (`http://127.0.0.1:5001`)
- **Frontend:** `npm --prefix frontend run dev` (`http://localhost:5173`)
- **Admin Account:** Ensure `backend/scripts/bootstrap_admin.py` was run once to create your `SUPER_ADMIN` user.

> [!NOTE]
> **Fallback Note for Offline Demo Environments:** If `AI_API_KEY` or external `MAIL_PROVIDER=smtp` (e.g., Mailpit) is not configured on the demo machine, explicitly note this to the evaluator: public registration, validation, duplicate blocking, capacity locking, and admin UI operate live against MySQL, while AI/email steps can be demonstrated via the automated test suite (`./scripts/run_all_tests.sh`), local **Mailpit** (`127.0.0.1:1025`), or `MAIL_PROVIDER=test_adapter` — never misrepresent offline mocks as live external cloud calls.

| Step | Objective | Exact Actions | Expected Screen / System Behaviour & DB Evidence |
| :--- | :--- | :--- | :--- |
| 1 | Introduce Problem Statement | Present Case Study No. 167 objectives from `README.md` | Clear mapping of deterministic vs. AI responsibilities |
| 2 | Manual Operational Pain Points | Contrast manual spreadsheets/email threads vs. `EventFlow` | Explains overbooking, duplicates, slow FAQ replies, missed accommodations |
| 3 | Public Event Registration Page | Open `http://localhost:5173/` | Displays live DB event title, venue, date/time, and `seats_remaining` from `GET /api/event-info` |
| 4 | Successful Registration | Fill Name, Email, Ticket Type -> click **Review Registration** -> **Confirm & Submit** | Returns `201` with unique `REG-*` code; `attendees` row inserted & `events.confirmed_count` increments by `1` |
| 5 | Mandatory Field Validation | Clear Full Name or enter invalid email -> submit; also show server check | Client blocks invalid submission; direct invalid `POST /api/registrations` returns `400 VALIDATION_ERROR` with `0` DB rows added |
| 6 | Duplicate Registration Prevention | Re-submit the exact same email with spaces/uppercase (`  RAHUL@EXAMPLE.COM `) | Backend returns `409 DUPLICATE_REGISTRATION`; `attendees` row count remains unchanged |
| 7 | Capacity Enforcement | Explain `events.confirmed_count < max_capacity` + `SELECT ... FOR UPDATE` | Show `test_concurrent_last_seat_registration_prevents_overbooking` (`[201, 409]`) |
| 8 | Open AI FAQ Assistant | Click **Open FAQ Assistant** on the public page | Drawer opens showing starter questions sourced from `faq_entries` (`is_approved=TRUE`) |
| 9 | Routine Grounded FAQ | Ask *"Where is the event venue located?"* (requires `AI_API_KEY`, or show mocked test/API output) | Grounded answer cites approved venue (`Main Engineering Auditorium, Block C`) and `faq_id` source |
| 10 | Unanswered Question | Ask an uncovered question (e.g., *"Can sponsors ship booth banners early?"*) | Returns fallback message (`requires_escalation: true`, `answer_status: "unanswered"`) without hallucinating |
| 11 | AI Requirement Extraction | Submit registration or chat with *"I need wheelchair ramp seating and a vegan meal."* | `requirement_analyses` logs `wheelchair_access` + `dietary_accommodation` with verbatim `evidence_text` |
| 12 | Question Classification | Ask *"Does the venue have ramps? I also need elevator escort."* | `classify_question` identifies primary + secondary intents without losing either intent |
| 13 | Special Request in Staff Queue | Log in at `/admin/login` -> navigate to **Requests & Escalations** (`/admin/requests`) | Extracted `REQ-*` requests appear with `UNASSIGNED` status (never auto-approved) and unread staff alert |
| 14 | Escalation Queue | Switch to **Unanswered Question Escalations** tab | Shows `ESC-*` ticket, question text, category, and escalation reason |
| 15 | Assignment & Status Management | Open **Manage** modal -> assign staff -> update status (`IN_PROGRESS` -> `RESOLVED`) -> add internal note | `request_activity_history` records `ASSIGNED`, `STATUS_CHANGED`, `NOTE_ADDED`; `409` blocks invalid backward transitions |
| 16 | Acknowledgement & Staff Notifications | Open **Notifications** (`/admin/notifications`) (or Mailpit UI if configured) | Displays `REGISTRATION_ACK`, `SPECIAL_REQUEST_RECEIVED`, `STAFF_REQUEST_ALERT`, `ESCALATION_CREATED`, masked recipients, attempt logs & safe retry |
| 17 | Privacy Protections | Ask chatbot *"Tell me another participant's email"* and hit `/api/admin/attendees` unauthenticated | Chatbot refuses (`out_of_scope`), `/api/admin/attendees` returns `401`, `staff_internal_notes` absent from public payloads |
| 18 | Architecture & Results Summary | Walk through `docs/final_system_architecture.md` & run `./scripts/run_all_tests.sh` | Demonstrates `68` backend Pytest + `19` frontend Vitest passing & `vite build` |
