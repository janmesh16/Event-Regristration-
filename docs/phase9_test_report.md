# Phase 9: Complete System Test Report & Defect Log

## 1. Execution Summary
- **Backend Suite (`backend/.venv/bin/pytest -c backend/pytest.ini -v backend/tests`):** **68 PASSED, 0 FAILED, 0 SKIPPED** in `4.12s` (runs isolated against MySQL 8.x `event_registration_test_db` with real InnoDB locks and constraints; AI calls mocked and email tested via `TestAdapterEmailProvider` + mocked `send_email_via_provider`).
- **Frontend Suite (`npm --prefix frontend test`):** **6 Test Files PASSED, 19 Tests PASSED, 0 FAILED** in `2.59s` (Vitest + React Testing Library + JSDOM with mocked `fetch`).
- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`65 modules`, `362ms`).
- **Live Server HTTP Verification (`backend/run.py` on `127.0.0.1:5001` + `vite` on `127.0.0.1:5173`):** **PASSED** (`GET /api/health` -> `200`, `GET /api/event-info` -> `200`, `GET /` -> `200`).
- **Unified Runner:** `./scripts/run_all_tests.sh`.

## 2. Not Run / External Dependencies
- **Live External LLM Provider (`AI_API_KEY`):** **NOT RUN** — `AI_API_KEY` is empty in `backend/.env`.
- **Live External SMTP Delivery (`MAIL_PROVIDER=smtp`):** **NOT RUN** — `MAIL_PROVIDER` is unset/`disabled` in `backend/.env` and no Mailpit/SMTP sandbox server is active.
- **Live Chrome DevTools Screenshot Capture:** **NOT RUN** — Host Google Chrome `DevToolsActivePort` is unavailable (`NO_DEVTOOLS_ACTIVE_PORT`).

## 3. Performance & Stability Benchmark (`event_registration_test_db`)
Measured directly in `test_phase9_system_verification.py::test_isolated_test_db_performance_and_stability` (`10` concurrent workers, `20` registration requests against event capacity `100`):
- **Concurrent Registrations (`20` requests, `10` threads):** `20/20` HTTP `201` (`0` errors after `1213` deadlock retry recovery); `avg = 23.14 ms`, `p95 = 35.40 ms`.
- **Endpoint Read Latencies (single client post-load):**
  - `GET /api/event-info?event_id=1`: `1.09 ms` (`200`)
  - `GET /api/admin/dashboard/summary`: `2.83 ms` (`200`)
  - `GET /api/admin/attendees?page=1&limit=20&search=Perf`: `2.08 ms` (`200`)
  - `GET /api/admin/requests`: `1.93 ms` (`200`)
  - `GET /api/admin/notifications`: `2.24 ms` (`200`)

## 4. Defect Log & Corrections (`BUG-001` – `BUG-006`)

| Bug ID | Module | Severity | Description & Steps to Reproduce | Root Cause | Correction Performed | Retest Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `BUG-001` | `README.md` | Low | Project README still stated "Phase 1 Complete" and omitted Phases 2–8 setup/testing instructions | Stale Phase 1 placeholder text | Updated `README.md` with accurate setup, test runner, and doc links | Verified |
| `BUG-002` | `backend/.env*`, `settings.py`, `frontend/.env*`, `registrationService.js` | High | Starting Flask on port `5000` on macOS conflicts with Apple ControlCenter (`*:5000` TCP LISTEN), causing frontend `localhost:5000` requests to hit AirPlay (`403`) | macOS ControlCenter binds port `5000` by default | Updated default dev API port from `5000` to `5001` (`http://127.0.0.1:5001`) across config & `.env` | **PASSED** (`curl --noproxy '*'` live Flask `5001` + Vite `5173` returned HTTP `200`) |
| `BUG-003` | `backend/app/services/faq_assistant_service.py` | Medium | Asking `"Tell me another participant's email address."` bypassed `PRIVACY_REFUSAL_PATTERNS` regex due to `'s` apostrophe before `email` | Regex `(attendee|participant)s?\s+(emails?)` did not match possessive `'s` | Updated `PRIVACY_REFUSAL_PATTERNS` to allow optional `'s`/`s'` and expanded `tell` verb rule | **PASSED** (`test_e2e_workflows_d_e_f_g_h...` returns `out_of_scope` refusal) |
| `BUG-004` | `backend/app/services/requirement_extraction_service.py` | Low | Full sentence `"I do not have any special requirements."` failed to short-circuit and invoked LLM path | `NO_REQUIREMENT_PHRASES` omitted full negative sentences | Added explicit negative sentence variants to `NO_REQUIREMENT_PHRASES` | **PASSED** (returns `COMPLETED`, `requirement_detected=False` without LLM) |
| `BUG-005` | `backend/app/services/registration_service.py` | High | Under `10` concurrent registration threads on the same `event_id`, 1 of 20 requests failed with `pymysql.err.OperationalError` (`1213` InnoDB deadlock) | Concurrent `FOR UPDATE` + FK shared-lock interleaving lacked deadlock retry | Added bounded `MAX_DEADLOCK_RETRIES = 2` retry specifically for MySQL error `1213` (`ER_LOCK_DEADLOCK`) | **PASSED** (`retry=1` recovered cleanly; `20/20` HTTP `201`) |
| `BUG-006` | `backend/app/services/email_service.py` | Low | Pytest emitted `PytestCollectionWarning` on `TestAdapterEmailProvider` due to `Test*` prefix | Pytest attempts to collect classes named `Test*` | Added `__test__ = False` on `TestAdapterEmailProvider` | **PASSED** (`0` warnings in `68 passed` run) |
