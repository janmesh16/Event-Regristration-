# Final AI and Prompt Engineering Documentation

---

## 1. LLM Provider & Model Configuration (`backend/app/services/llm_service.py`)
- Configured via `AI_PROVIDER` (`gemini` or `openai`), `AI_MODEL_NAME` (default `gemini-2.5-flash`), `AI_API_KEY`, optional `AI_BASE_URL`, `AI_TIMEOUT_SECONDS` (`15`), `AI_TEMPERATURE` (`0.0`), and `AI_MAX_RETRIES` (`1`).
- Enforces JSON-only outputs (`responseMimeType: application/json` for Gemini, `response_format: {type: json_object}` for OpenAI) and strips code fences cleanly in `_extract_json_text`.
- Missing API key -> `503 AI_SERVICE_UNAVAILABLE`; HTTP `429` -> `429 RateLimitExceededError`.

## 2. Grounding Strategy & FAQ Retrieval (`faq_retrieval_service.py`)
- Only queries `faq_entries` where `is_approved = TRUE AND is_active = TRUE AND event_id = :event_id`. Unapproved drafts, inactive entries, and other events are never exposed to the LLM.
- Uses tokenized keyword + domain synonym expansion (`SYNONYM_GROUPS`) combined with recent conversation user turns (`top_k = 5`). If zero relevant FAQs match, the backend immediately returns `UNANSWERED_FALLBACK_MESSAGE` (`requires_escalation = true`) without calling the LLM.

## 3. Core Prompt Templates (`backend/app/prompts/`)
1. **Main FAQ System Prompt (`faq_assistant_prompt.py`):** Instructs the model to answer exclusively from `<approved_faq_context>`, forbid inventing dates/venues/policies/approvals, cite exact `faq_id` integers, refuse privacy/secret probes, and return JSON `{intent, answer, answer_status, requires_escalation, sources}`.
2. **Question Classification Prompt (`question_classification_prompt.py`):** Classifies `<attendee_message>` into 1 `primary_intent` + `secondary_intents` across the 7 closed taxonomy labels (`event_faq`, `registration_support`, `accessibility_information`, `special_accommodation_request`, `other_event_question`, `out_of_scope`, `unclear`), separating informational accessibility queries from personal accommodation requests, and extracting `faq_query`.
3. **Requirement Extraction Prompt (`requirement_extraction_prompt.py`):** Extracts only explicitly stated requirements across 9 categories (`wheelchair_access`, `mobility_assistance`, `visual_accessibility`, `hearing_accessibility`, `communication_support`, `dietary_accommodation`, `other_accommodation`, `none`, `unclear`), forbidding inferred diagnoses and requiring verbatim `evidence_text` copied from `<attendee_message>`.

## 4. Structured AI Output Validation
- **FAQ (`_validate_and_normalize_ai_output`):** Verifies types/enums and rejects any cited `faq_id` not present in the retrieved subset. Malformed/ungrounded LLM outputs return `trusted_ai_output = False` + deterministic unanswered fallback so invalid AI responses never fabricate answers or create trusted escalations.
- **Classification (`validate_classification_output`):** Verifies closed category enums, confidence band (`high|medium|low`), and boolean flags; falls back safely to `unclear` + `clarification_needed = True` on invalid JSON.
- **Extraction (`validate_extraction_output`):** Verifies normalized verbatim `evidence_text` literally exists inside the attendee's original message (`_normalize_ws(evidence) in normalized_msg`), discarding hallucinated items.

## 5. Conversation Context, Unanswered Handling & Prompt Injection Defense
- Conversation turns are persisted in `assistant_turns` keyed by `(event_id, SHA-256(session_id))` (session isolation).
- Validated unanswered FAQ questions (`trusted_ai_output=True`, `answer_status='unanswered'`, `requires_escalation=True`) trigger `route_escalation_from_chat` to create an idempotent `escalations` ticket + coordinator notification.
- Pre-LLM `PRIVACY_REFUSAL_PATTERNS` immediately intercept attendee PII queries (including possessive `"another participant's email address"`), SQL/table export probes, and system-prompt/API-key extraction attempts before any LLM call; untrusted user text is wrapped inside `<attendee_message>` delimiters.

## 6. AI Processing vs. Deterministic Business Logic
| Responsibility | Handled By | Guarantee |
| :--- | :--- | :--- |
| Understanding natural-language questions | LLM (`faq_assistant_service`) | Strictly grounded in approved FAQs; validated by backend |
| Extracting attendee requirements | LLM (`requirement_extraction_service`) | Verbatim `evidence_text` verified by backend; never auto-approved |
| Classifying question intent(s) | LLM (`question_classification_service`) | Enum-validated across 7 closed categories |
| Required-field, email, & duplicate rules | Deterministic Backend + MySQL `UNIQUE` | AI never validates or modifies registration eligibility |
| Capacity locking & transactions | MySQL InnoDB `FOR UPDATE` + Flask | Registration succeeds even when LLM is offline (`FAILED` analysis retried later) |
| Special request & escalation creation | Deterministic Routing + `idempotency_key` | Backend decides record creation after schema validation |

## 7. Privacy & Testing Distinction
- Attendee PII (`attendees.email`, `phone`, `notes_submitted` of other users) is never passed to FAQ prompts.
- **Mocked AI Tests (`PASSED`):** `test_faq_assistant.py`, `test_phase6_extraction_classification.py`, `test_phase7_routing_escalations.py`, and `test_phase9_system_verification.py` test all validators, prompts, fallbacks, and injection rules with mocked `generate_structured_json`.
- **Live LLM Provider Tests (`NOT RUN`):** Live external API requests require setting `AI_API_KEY` in `backend/.env`.
