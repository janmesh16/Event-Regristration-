# AI-Powered FAQ Assistant — Phase 5 Specification

**Project:** AI-Powered Event Registration Assistant (Case Study No. 167)  
**Scope:** Grounded FAQ Knowledge Base, Configurable LLM Integration, Conversation Context, Privacy Guardrails, and React Chatbot UI  

---

## 1. FAQ Assistant Architecture

The FAQ assistant follows a strict backend-mediated architecture (extended in Phase 6 with question classification and requirement extraction):
1. **React Chatbot UI (`frontend/src/components/assistant/ChatAssistant.jsx`)** collects attendee questions and renders verified answers, source badges, and escalation flags.
2. **Backend API (`POST /api/assistant/message`)** validates inputs, applies rate limiting, classifies intent(s) (`question_classification_service.py`), extracts explicit requirements when present (`requirement_extraction_service.py`), retrieves approved+active FAQs for informational intents, validates LLM JSON output, and persists bounded conversation turns.
3. **LLM Service (`backend/app/services/llm_service.py`)** communicates via HTTPS with the configured LLM provider (`gemini` or `openai`) using environment variables—never exposing API keys to the frontend.

---

## 2. LLM Provider Configuration

Configured strictly via environment variables in `backend/.env` (never committed or hardcoded):

```env
AI_PROVIDER=gemini                 # Supported: gemini | openai
AI_MODEL_NAME=gemini-2.5-flash     # Model identifier for the chosen provider
AI_API_KEY=                        # Or GEMINI_API_KEY / OPENAI_API_KEY
# AI_BASE_URL=                     # Optional custom endpoint override
AI_TIMEOUT_SECONDS=15
AI_TEMPERATURE=0.0
AI_MAX_RETRIES=1
ASSISTANT_RATE_LIMIT_PER_MINUTE=30
```

- Missing `AI_API_KEY` returns HTTP `503 AI_SERVICE_UNAVAILABLE` safely without fabricating responses.
- Timeouts, upstream `429` rate limits, and provider `5xx` errors are handled gracefully with bounded retries and safe user-facing messages.

---

## 3. Approved FAQ Knowledge-Base Design

- Uses MySQL `faq_entries` table (enhanced in Migration `003` with `is_active BOOLEAN NOT NULL DEFAULT TRUE` and composite index `idx_faq_event_approved_active`).
- Public assistant retrieval (`FaqEntryModel.list_public_approved_active`) strictly requires `event_id = :id AND is_approved = TRUE AND is_active = TRUE`.
- Authorized administrators manage FAQ entries at `/admin/faqs` (`GET /api/admin/faqs`, `POST /api/admin/faqs`, `PATCH /api/admin/faqs/{faq_id}`), protected by `HttpOnly` cookie sessions and CSRF tokens.

---

## 4. FAQ Retrieval Strategy

Implemented in [faq_retrieval_service.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/services/faq_retrieval_service.py):
- Tokenizes the attendee's question (excluding stopwords such as `"event"`), expands domain synonym groups (timing, venue, accessibility, registration, certificates, entry requirements), and includes recent user-turn context for short follow-up questions (`<= 5` content tokens).
- Scores `keywords`, `question`, `category`, and `answer`, returning only the top relevant subset (`top_k = 5`, `score > 0`) for that specific `event_id`.
- If no approved+active FAQ matches or exists, the assistant returns an `unanswered` escalation-required response without inventing facts.

---

## 5. Grounded Prompt Design

Defined in [faq_assistant_prompt.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/prompts/faq_assistant_prompt.py), isolated from route handlers:
- Restricts answers exclusively to `<approved_faq_context>` (prohibiting inventing dates, venues, schedules, certificate policies, registration rules, or facilities).
- Treats both `<approved_faq_context>` and `<attendee_question>` as untrusted/reference text, prohibiting instruction overrides.
- Prohibits revealing attendee records, system prompts, or API credentials.

---

## 6. Structured Response Contract

LLM responses must parse to a strict JSON contract:
- **Answered:** `{"intent": "event_faq", "answer": "...", "answer_status": "answered", "requires_escalation": false, "sources": [{"faq_id": 2, "topic": "Certificates"}]}`
- **Unanswered:** `{"intent": "event_faq", "answer": "...", "answer_status": "unanswered", "requires_escalation": true, "sources": []}`

Backend verification in [faq_assistant_service.py](file:///Users/janmeshravindrarohida/Documents/Event%20Regristration%20/backend/app/services/faq_assistant_service.py) strips/rejects any `faq_id` not present in that turn's retrieved context, overrides `topic` with the authoritative database `category`, and downgrades any ungrounded or malformed response to `unanswered` (`requires_escalation = true`).

---

## 7. Conversation Context Management

- Client generates a high-entropy `session_id` (`sess_<uuid>`) held in React state (resettable via **New Chat**).
- Backend hashes `session_id` with SHA-256 (`assistant_turns.session_token_hash`) and scopes lookups strictly by `(event_id, session_token_hash)`, retrieving only the last 4 messages (2 exchanges).
- One user's session cannot read another user's conversation context.

---

## 8. API Endpoints

- `POST /api/assistant/message` — Public rate-limited endpoint returning grounded FAQ answers or escalation-required flags.
- `GET /api/event-info` — Updated to return `faqs` filtered to `is_approved = TRUE AND is_active = TRUE`.
- `GET /api/admin/faqs`, `POST /api/admin/faqs`, `PATCH /api/admin/faqs/{faq_id}` — Admin FAQ knowledge-base management.

---

## 9. Privacy Protections

- No public access to `attendees` or other users' registrations; LLM receives zero attendee database access.
- Deterministic privacy & prompt-injection detector refuses queries asking for attendee lists, emails, system prompts, or API keys.
- In-memory sliding-window rate limiter (`ASSISTANT_RATE_LIMIT_PER_MINUTE`) protects `/api/assistant/message`.

---

## 10. Testing Methodology

- **Backend (`backend/tests/test_faq_assistant.py`):** Real MySQL `event_registration_test_db` for FAQ filtering (`is_approved`, `is_active`, `event_id` isolation), conversation turns (`assistant_turns`), admin FAQ CRUD, and rate limiting; mocked `httpx.post` for deterministic LLM JSON, paraphrase, malformed JSON, timeout, HTTP 500, and 429 retry verification.
- **Frontend (`frontend/src/__tests__/ChatAssistant.test.jsx`):** React Testing Library verification of starter questions from approved FAQs, loading indicator, source chips, unanswered escalation badge, error display, and conversation reset.

---

## 11. Known Limitations

- Real live LLM provider calls require setting `AI_API_KEY` (or `GEMINI_API_KEY` / `OPENAI_API_KEY`) in `backend/.env`.
- Persistent escalation ticket creation (`escalations` table) and AI special-request extraction/classification are deferred to later phases; Phase 5 returns `requires_escalation: true` in the response payload.
