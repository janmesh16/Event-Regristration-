# AI-Powered Event Registration Assistant

**Case Study No. 167 – AI and Prompt Engineering**

---

## Project Overview

The **AI-Powered Event Registration Assistant** (`EventFlow`) is a full-stack web application built across Phases 1–10 to automate event attendee registration, grounded FAQ question answering, attendee requirement extraction, question classification, special-request staff routing, coordinator escalations, and transactional email notifications.

Manual event registration workflows often suffer from fragmented spreadsheets, inconsistent field validation, accidental duplicate sign-ups, seat overbooking, slow responses to repetitive attendee inquiries, and missed accessibility or dietary requests. This system solves those operational challenges by separating **deterministic backend rules** (validation, duplicate prevention, and capacity locking in Flask + MySQL) from **structured, grounded LLM processing** (understanding natural-language questions, classifying intent, and extracting verbatim-backed accommodation requirements).

---

## Problem Statement

> An event organizer receives registrations and attendee questions. Create an automation that validates registration data, answers routine questions from approved event information, and routes special requests.

---

## Project Objectives

1. **Connect registration forms and event FAQ content.**
2. **Prompt extraction of attendee requirements and classification of questions.**
3. **Use deterministic checks for required fields, capacity and duplicate registrations.**
4. **Route accessibility or special accommodation requests to event staff.**

---

## Implemented Features

- **Public Event Registration Interface:** Responsive React + Vite registration portal displaying live event details, remaining seats, review-before-submit flow, confirmation codes (`REG-*`), and client- + server-side validation feedback.
- **Deterministic Registration Validation Engine:** Server-authoritative mandatory field checks, email normalization, duplicate `(event_id, normalized_email)` rejection (`409`), and InnoDB `SELECT ... FOR UPDATE` row-level capacity locking with deadlock retry (`1213`).
- **Grounded AI FAQ Assistant:** Interactive attendee chatbot that retrieves approved, active event FAQs, enforces strict grounding (citing verified `faq_id` sources), tracks isolated multi-turn session history, and refuses attendee privacy or prompt-injection probes.
- **AI Requirement Extraction & Question Classification:** Classifies messages across 7 intents (`event_faq`, `registration_support`, `accessibility_information`, `special_accommodation_request`, `other_event_question`, `out_of_scope`, `unclear`), extracts explicit requirements with verbatim `evidence_text`, and stores auditable `requirement_analyses`.
- **Special Request Routing & Escalation Management:** Automatically routes validated requirements (`UNASSIGNED`, never auto-approved) into `special_requests`, escalates unanswered queries into `escalations`, enforces `COORDINATOR` / `SUPER_ADMIN` / event-scoped `EVENT_STAFF` permissions, supports assignment/reassignment, validates status transitions (`409 INVALID_STATUS_TRANSITION`), and records `staff_internal_notes` + `request_activity_history`.
- **Transactional Notification Outbox & Email Templates:** Generates post-commit registration confirmations, non-approval special-request acknowledgements, staff alerts, assignment notices, coordinator escalations, and attendee status updates using Jinja2 autoescaped HTML/plain-text templates, exponential transient retries, and atomic `FOR UPDATE` dispatch locking.
- **Protected Administrator Portal (`/admin/*`):** Argon2id password hashing, `HttpOnly` cookie sessions, CSRF protection, dashboard KPIs, searchable/paginated attendee directory, request & escalation queue management, FAQ knowledge base CRUD/approval, and notification monitoring (`/admin/notifications`).

---

## Technology Stack

| Layer | Technology & Version |
| :--- | :--- |
| **Frontend** | React `19`, Vite `6.0.11`, JavaScript (ES Modules), CSS |
| **Frontend Testing** | Vitest `3.0.5`, `@testing-library/react` `16.2.0`, `jsdom` `26.0.0` |
| **Backend** | Python `3.14.3`, Flask `3.1.0`, Flask-Cors `5.0.1`, httpx `>=0.28`, argon2-cffi `>=23.1`, PyMySQL `1.1.1` |
| **Backend Testing** | Pytest `8.3.5` (against isolated MySQL `event_registration_test_db`) |
| **Database** | MySQL (InnoDB relational schema, 14 tables, CHECK / FK / UNIQUE constraints) |
| **AI Integration** | Configurable REST adapter (`gemini` / `openai`) via `httpx` with strict JSON validation |
| **Email Integration** | Configurable `SmtpEmailProvider` (`smtplib`) & `TestAdapterEmailProvider` + Jinja2 templates |

---

## Project Architecture

```mermaid
flowchart LR
    Attendee([Attendee Browser]) --> ReactUI[React + Vite Frontend :5173]
    Admin([Coordinator / Staff]) --> ReactUI
    ReactUI -->|JSON + HttpOnly Cookie + CSRF| FlaskAPI[Flask REST API :5001]
    FlaskAPI --> RegEngine[Registration Validation & Capacity Service]
    FlaskAPI --> AIServices[FAQ Retrieval, Extraction & Classification]
    FlaskAPI --> Routing[Request Routing & Escalation Service]
    FlaskAPI --> AdminSvc[Admin Auth & Management Services]
    FlaskAPI --> NotifSvc[Notification Outbox & Dispatcher]
    RegEngine --> MySQL[(MySQL InnoDB :3306)]
    AIServices --> MySQL
    Routing --> MySQL
    AdminSvc --> MySQL
    NotifSvc --> MySQL
    AIServices -.->|Optional External API| LLM[Gemini / OpenAI API]
    NotifSvc -.->|Optional SMTP / Sandbox| SMTP[SMTP Server / Mailpit]
```

See [docs/final_system_architecture.md](docs/final_system_architecture.md) for detailed component diagrams and data flows.

---

## Project Directory Structure

```text
.
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── run.py
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py
│   ├── scripts/
│   │   └── bootstrap_admin.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── db.py
│   │   ├── models/          # 9 MySQL data-access modules
│   │   ├── prompts/         # FAQ, extraction, & classification system prompts
│   │   ├── routes/          # registration_routes, assistant_routes, admin_routes
│   │   ├── schemas/         # strict payload & query validators
│   │   ├── services/        # registration, AI, routing, email, outbox services
│   │   ├── templates/emails/# HTML & plain-text Jinja2 templates
│   │   └── utils/           # auth, errors, logging_utils, rate_limiter, validators
│   └── tests/               # 7 Pytest integration/security/concurrency suites (68 tests)
├── database/
│   ├── schema.sql
│   ├── seed_data.sql
│   └── migrations/          # 001 through 006 idempotent SQL migrations
├── docs/                    # Architecture, DB, API, AI, QA, Demo, & Viva guides
├── frontend/
│   ├── .env.example
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── __tests__/       # 6 Vitest UI & E2E responsive test suites (19 tests)
│       ├── components/      # Public form, FAQ chat, admin drawers/modals
│       ├── hooks/
│       ├── pages/           # RegistrationPage + 6 admin portal pages
│       ├── services/
│       └── styles/
└── scripts/
    └── run_all_tests.sh
```

---

## Installation Requirements

- **Python** 3.12+ (verified on Python `3.14.3`)
- **Node.js** 18+ and **npm**
- **MySQL Server** 8.x (`127.0.0.1:3306`)
- Optional for live external integrations: `AI_API_KEY` (Gemini/OpenAI) and an SMTP server (or local **Mailpit**)

---

## Environment Configuration

Placeholder configurations are provided in [.env.example](.env.example), [backend/.env.example](backend/.env.example), and [frontend/.env.example](frontend/.env.example). **Never commit `.env` files, database passwords, SMTP credentials, or AI API keys.**

1. **Backend (`backend/.env`):** Set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_TEST_DATABASE`, and `FLASK_PORT=5001` (avoids macOS ControlCenter port `5000` conflict).
2. **AI Provider:** Set `AI_PROVIDER=gemini` (or `openai`), `AI_MODEL_NAME`, and `AI_API_KEY` when enabling live LLM calls.
3. **Email Provider:** Set `MAIL_PROVIDER=disabled` (default), `test_adapter`, or `smtp` with `MAIL_HOST`, `MAIL_PORT`, `MAIL_FROM_ADDRESS`, and optional TLS credentials.
4. **Frontend (`frontend/.env`):** Set `VITE_API_BASE_URL=http://127.0.0.1:5001`, `VITE_DEMO_MODE=false`.

---

## Database Setup

```bash
mysql -u root -e "CREATE DATABASE IF NOT EXISTS event_registration_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -e "CREATE DATABASE IF NOT EXISTS event_registration_test_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

mysql -u root event_registration_db < database/schema.sql
mysql -u root event_registration_db < database/seed_data.sql
mysql -u root event_registration_test_db < database/schema.sql
```

If upgrading an existing Phase 1–7 database, apply migrations in order (`database/migrations/001_*.sql` through `006_*.sql`). Verify with `SHOW TABLES;` (14 `InnoDB` tables).

---

## Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edit MySQL/AI/Mail values locally

# Bootstrap the initial SUPER_ADMIN account (required before admin login)
ADMIN_BOOTSTRAP_EMAIL=coordinator@example.com \
ADMIN_BOOTSTRAP_USERNAME=coordinator \
ADMIN_BOOTSTRAP_FULL_NAME="Lead Coordinator" \
ADMIN_BOOTSTRAP_PASSWORD="YourStrongPassword#2026" \
.venv/bin/python scripts/bootstrap_admin.py

.venv/bin/python run.py
```

Flask listens on `http://127.0.0.1:5001`.

---

## Frontend Setup

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Vite serves the application at `http://localhost:5173`.

---

## Application Usage

- **Attendee Registration (`/`):** View live event title, schedule, venue, and remaining seats; complete required fields (`Full Name`, `Email Address`, `Ticket Type`) plus optional `Special Requirements`; review and confirm to receive a `REG-*` code.
- **AI FAQ Assistant:** Click **Open FAQ Assistant** on the public page to ask approved event questions or request assistance. Uncovered questions escalate to coordinators.
- **Administrator Portal (`/admin/login`):** Sign in with bootstrapped credentials to access:
  - `/admin/dashboard`: Live metrics, event capacity overview, recent registrations, and trends.
  - `/admin/attendees`: Search, filter, paginate, and inspect individual attendee records.
  - `/admin/requests`: Manage AI-extracted `special_requests` and unanswered `escalations`, assign staff, transition statuses, record internal notes, and view audit history.
  - `/admin/notifications`: Inspect outbox delivery logs (with masked recipient emails), delivery attempt history, and manually retry eligible failures.
  - `/admin/faqs`: Create, edit, approve, and toggle event FAQ entries.

---

## Testing

Execute the complete automated suite (68 backend Pytest tests in `event_registration_test_db` + 19 frontend Vitest tests + production Vite build):

```bash
./scripts/run_all_tests.sh
```

Or run individually:

```bash
backend/.venv/bin/pytest -c backend/pytest.ini -v backend/tests
npm --prefix frontend test
npm --prefix frontend run build
```

---

## API Documentation

Full endpoint payloads, responses, authentication requirements, and error codes are documented in [docs/final_api_reference.md](docs/final_api_reference.md).

---

## Security and Privacy

- **Admin Auth & RBAC:** Argon2id password hashing, `HttpOnly` cookie sessions (`admin_sessions`), CSRF token validation, and role/event scoping (`SUPER_ADMIN`, `COORDINATOR`, `EVENT_STAFF`).
- **Attendee Isolation:** Public routes never return attendee lists, other registrants' data, `staff_internal_notes`, or AI `requirement_analyses`.
- **AI & Email Hardening:** Prompt-injection delimiters + pre-LLM privacy refusal regex, strict JSON + `faq_id` + verbatim `evidence_text` validation, Jinja2 HTML autoescaping, recipient masking in admin monitoring, and CRLF email header-injection blocking.

See [docs/privacy_and_security_checklist.md](docs/privacy_and_security_checklist.md) for verification evidence.

---

## Known Limitations

- **External LLM & SMTP Verification:** Automated verification used mocked LLM responses and `TestAdapterEmailProvider` / mocked SMTP errors because `AI_API_KEY` and `MAIL_PROVIDER` are unset in local `backend/.env`. Live external LLM and SMTP delivery remain **NOT RUN** until credentials are supplied.
- **Browser Visual Screenshots:** Live Chrome DevTools screenshots could not be captured cleanly in this environment (`DevToolsActivePort` unavailable); UI rendering was verified via Vitest + JSDOM and live HTTP checks.
- **Rate Limiter Storage:** Uses an in-process thread-safe sliding-window rate limiter; multi-worker production deployments would benefit from a shared Redis backend.

---

## Future Enhancements

- External transactional email API adapters (e.g., SendGrid / Amazon SES HTTP webhooks) with delivery webhook reconciliation.
- SMS / WhatsApp notification channels if requested in later phases.
- Multi-event public selector & self-service registration cancellation/modification links.
- Shared Redis store for distributed rate limiting and background task scheduling.

---

## Academic Project Information

- **Project Title:** AI-Powered Event Registration Assistant (`EventFlow`)
- **Coursework Reference:** Case Study No. 167 – AI and Prompt Engineering
- **Detailed Guides:** [Architecture](docs/final_system_architecture.md) · [Database](docs/final_database_documentation.md) · [API Reference](docs/final_api_reference.md) · [AI Design](docs/final_ai_implementation.md) · [Setup Guide](docs/setup_and_execution_guide.md) · [QA Report](docs/final_quality_assurance_report.md) · [Deliverables](docs/case_study_deliverables.md) · [Demo Guide](docs/project_demonstration_guide.md) · [Viva Prep](docs/viva_preparation.md)
