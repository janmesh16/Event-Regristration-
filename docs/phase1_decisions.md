# Phase 1 Decisions, Assumptions, Risks, and Dependencies

**Project:** AI-Powered Event Registration Assistant (Case Study No. 167)  
**Phase:** Phase 1 — Project Foundation and System Architecture

---

## 1. Technology Decisions

| Area | Selected Choice | Rationale |
| :--- | :--- | :--- |
| **Frontend** | React + Vite (JavaScript, CSS) | Matches project specification; fast local dev server, clean component isolation, zero unnecessary TypeScript/framework overhead. |
| **Backend** | Python + Flask (REST API) | Lightweight, modular Blueprints architecture with explicit control over SQL transactions, validation schemas, and AI orchestration. |
| **Database** | MySQL 8.x (InnoDB) | Required relational store supporting ACID transactions, `SELECT ... FOR UPDATE` row locking, `CHECK` constraints, `UNIQUE` indexes, and `utf8mb4`. |
| **AI Integration** | Provider-agnostic adapter + structured JSON mode | Keeps model/vendor swappable via env vars (`AI_PROVIDER`, `AI_MODEL_NAME`) while enforcing machine-verifiable JSON output. |
| **Auth & Passwords** | JWT Bearer Tokens + Argon2id/bcrypt | Stateless API auth for the React admin SPA with industry-standard salted password hashing. |
| **Validation** | Explicit schema validation (e.g., Pydantic or Marshmallow) | Uniformly validates both inbound REST payloads and outbound LLM JSON responses before DB writes. |

---

## 2. Architecture Decisions

1. **Workspace Root Alignment:** The existing workspace directory (`/Users/janmeshravindrarohida/Documents/Event Regristration `) serves directly as the project root (`AI-Event-Registration-Assistant/`) rather than adding a redundant nested folder.
2. **Strict Separation of Deterministic Logic vs. AI:** Required-field validation, email normalization (`TRIM` + `LOWER`), duplicate prevention (`UNIQUE (event_id, normalized_email)`), and seat capacity (`confirmed_count < max_capacity`) never depend on LLM behavior.
3. **Pessimistic Row Locking for Registration:** `SELECT ... FOR UPDATE` on the `events` row prevents race conditions during simultaneous registrations, avoiding overselling seats.
4. **No External Network Calls Inside DB Locks:** AI extraction on optional registration notes is executed *outside* the `events` row-lock window so slow LLM responses never stall concurrent registrations.
5. **Isolated Prompt Repository:** All prompts reside in `backend/app/prompts/` as dedicated template files separated from Python routing and database logic.
6. **Human-in-the-Loop for Special Requests & Escalations:** AI may detect and classify accommodation requests or flag unanswered queries, but cannot approve accommodations or fabricate answers.

---

## 3. Assumptions

1. **Single Primary Active Event Default (Multi-Event Ready):** While the coursework demo typically centers on one active event, `events` is modeled as a full relational parent table (`event_id` FK everywhere) so multiple events are supported cleanly without future schema rewrites.
2. **Local/Academic MySQL Instance:** Development and demonstration will run against a local or containerized MySQL 8.x server configured via environment variables.
3. **Public Unauthenticated Attendees:** Attendees do not need accounts/passwords to register or ask the FAQ assistant questions; registration uniqueness is keyed by `(event_id, normalized_email)`.
4. **Email Delivery Optional in Local Dev:** `notification_logs` supports `channel = 'LOG_ONLY'` and `delivery_status = 'SIMULATED'` so registration acknowledgements work reliably offline or without SMTP credentials during academic demos, while supporting SMTP/API dispatch when configured.
5. **Pre-approved FAQs Required:** Coordinators will populate and approve `faq_entries` (`is_approved = TRUE`) before public use; otherwise, the AI assistant will safely escalate event questions.

---

## 4. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
| :--- | :--- | :--- | :--- |
| **LLM Hallucination (fake dates/policies)** | High | Medium | Inject only approved `faq_entries` + `events` data; require `grounded_faq_ids`; validate IDs in backend; abstain & escalate if unsupported. |
| **AI Auto-Approving Accommodations** | High | Medium | Explicit prompt prohibition + backend hardcodes `status = 'PENDING'` on all AI-created `special_requests` + standard UI disclaimer. |
| **Prompt Injection via Chat or Notes** | Medium | Medium | Wrap user input in delimiters, instruct model to ignore embedded directives, enforce strict JSON schema, and never grant AI DB/tool access. |
| **Concurrent Registration Overbooking** | High | Medium | InnoDB transaction with `SELECT ... FOR UPDATE` + `CHECK (confirmed_count <= max_capacity)` + `UNIQUE (event_id, normalized_email)`. |
| **PII Leakage via Chat or Logs** | High | Low–Med | Public endpoints never query `attendees` lists; structured logger redacts emails, phone numbers, tokens, and accommodation text. |
| **LLM API Outage / Malformed JSON** | Medium | Medium | Timeout bounds, strict JSON parser, deterministic fallback response + automatic `AI_VALIDATION_FALLBACK` escalation record. |

---

## 5. Dependencies

- **Runtime & Tooling (to be installed in Phase 2+):**
  - Python 3.10+ (Flask, MySQL driver, schema validation library, password hashing library, JWT library, LLM SDK/HTTP client, `pytest`).
  - Node.js 18+ & npm (React, Vite).
  - MySQL Server 8.0+.
- **External Service Dependencies:**
  - Configurable LLM API endpoint and valid `AI_API_KEY` (with a mock/deterministic test adapter planned for offline automated testing).
  - Optional SMTP or transactional email service for live registration acknowledgement emails.

---

## 6. Decisions Pending Phase 2+ Implementation

The following implementation details are intentionally deferred until Phase 2 (Backend & Database implementation) and Phase 3 (AI Integration):

1. **MySQL Access Layer:** Choose between `SQLAlchemy` (with explicit `with_for_update()`) vs. `mysql-connector-python` / `PyMySQL` raw parameterized queries.
2. **Schema Validation Library:** Finalize `Pydantic v2` vs. `Marshmallow` for request and LLM JSON validation.
3. **Default LLM Provider for Coursework Demo:** Select primary provider/model (e.g., Gemini API or OpenAI API) behind `ai_provider.py` based on available API quota.
4. **Notification Transport:** Decide whether Phase 2 uses `LOG_ONLY` simulated acknowledgements by default with optional SMTP configuration.
5. **Admin Seeding Mechanism:** Decide CLI/seed workflow for creating the initial `SUPER_ADMIN` user with hashed credentials without committing default passwords.
6. **Rate-Limiting Strategy:** Choose in-memory vs. Flask-Limiter configuration for `/api/registrations` and `/api/assistant/message`.
