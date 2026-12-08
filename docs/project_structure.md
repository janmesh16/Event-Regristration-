# Project Directory Structure

**Workspace Root:** `/Users/janmeshravindrarohida/Documents/Event Regristration ` (corresponding to `AI-Event-Registration-Assistant/` in the project blueprint)  
**Phase:** Phase 1 — Foundation and Skeleton Established

> [!NOTE]
> **Workspace Root Adaptation:** Because the active project workspace folder is already the repository root, `frontend/`, `backend/`, `database/`, `docs/`, `.gitignore`, and `README.md` are placed directly at the workspace root rather than nested inside an extra `AI-Event-Registration-Assistant/` subfolder. This keeps `git`, Python virtual environments, and Vite tooling clean at the top level.

---

## 1. Complete Folder Tree

```text
Event Regristration / (AI-Event-Registration-Assistant root)
├── frontend/
│   ├── public/                  # Static public assets served verbatim by Vite
│   └── src/
│       ├── components/          # Reusable UI components (forms, chat bubbles, modals, tables)
│       ├── pages/               # Route-level views (Registration, Assistant, Admin Dashboard, Requests)
│       ├── services/            # REST API client wrappers (fetch/axios calls to Flask backend)
│       ├── hooks/               # Custom React hooks (form state, auth context, polling/chat state)
│       └── assets/              # Images, icons, global stylesheets
│
├── backend/
│   ├── app/
│   │   ├── routes/              # Flask Blueprints for public, assistant, and admin REST endpoints
│   │   ├── models/              # Database access models / repository layer mapped to MySQL tables
│   │   ├── services/            # Deterministic business logic (registration tx, AI orchestration, notifications)
│   │   ├── schemas/             # Request/response & LLM JSON output validation schemas
│   │   ├── prompts/             # Isolated, versioned LLM prompt templates (no business logic)
│   │   └── utils/               # Security helpers, email normalization, PII-safe logging, error handlers
│   ├── tests/                   # Unit, integration, transaction-concurrency, and AI-schema tests
│   ├── config/                  # Environment-driven Flask configuration classes (dev/test/prod)
│   ├── run.py                   # Application entrypoint (Phase 1 placeholder; implemented in Phase 2)
│   └── requirements.txt         # Pinned Python dependencies (Phase 1 placeholder; populated in Phase 2)
│
├── database/
│   ├── schema.sql               # MySQL DDL script (Phase 1 placeholder; implemented in Phase 2)
│   └── seed_data.sql            # Approved sample event, FAQs, and test admin seed (Phase 1 placeholder)
│
├── docs/
│   ├── architecture.md          # System architecture, data flows, security summary, Mermaid diagram
│   ├── api_contract.md          # REST API specifications, payloads, errors, auth requirements
│   ├── database_schema.md       # Relational MySQL table specs, safe registration tx, Mermaid ER diagram
│   ├── ai_prompt_design.md      # Prompt specifications, JSON output contract, grounding & escalation rules
│   ├── project_structure.md     # This directory & module responsibility reference
│   └── phase1_decisions.md      # Technology choices, assumptions, risks, and pending decisions
│
├── .gitignore                   # Excludes .env, venv, node_modules, build artifacts, logs, OS files
└── README.md                    # Project overview, stack, documentation index, and development roadmap
```

---

## 2. Directory & Planned Module Responsibilities

### 2.1 `frontend/` *(Phases 2 & 4 Implemented)*
- **`frontend/src/components/`**: Public registration components (`Header.jsx`, `EventInfo.jsx`, `FormField.jsx`, `RegistrationForm.jsx`, `RegistrationSuccess.jsx`, `LoadingIndicator.jsx`, `ErrorMessage.jsx`) and **`frontend/src/components/admin/`** (`AdminSidebar.jsx`, `AdminHeader.jsx`, `DashboardCard.jsx`, `AttendeeFilters.jsx`, `AttendeeTable.jsx`, `Pagination.jsx`, `AttendeeDetails.jsx`).
- **`frontend/src/pages/`**: `RegistrationPage.jsx` and **`frontend/src/pages/admin/`** (`AdminLoginPage.jsx`, `AdminDashboardPage.jsx`, `AttendeeManagementPage.jsx`).
- **`frontend/src/services/`**: `registrationService.js`, `registrationMockAdapter.js`, `adminService.js`.
- **`frontend/src/hooks/`**: `useRegistration.js`, `useAdminAuth.js`, `useAttendees.js`.
- **`frontend/src/styles/`**: `registration.css`, `admin.css`.

### 2.2 `backend/` *(Phases 3 & 4 Implemented for Registration & Admin)*
- **`backend/app/routes/`**: `registration_routes.py`, `admin_routes.py`.
- **`backend/app/models/`**: `event.py`, `attendee.py`, `admin_user.py`, `admin_queries.py`.
- **`backend/app/services/`**: `registration_service.py`, `admin_auth_service.py`, `admin_service.py` (AI/notification services deferred to later phases).
- **`backend/app/schemas/`**: `registration_schema.py`, `admin_schema.py`.
- **`backend/app/prompts/`**: Empty placeholder (AI integration deferred to later phases).
- **`backend/app/utils/`**: `validators.py`, `errors.py`, `logging_utils.py`, `auth.py`.
- **`backend/scripts/`**: `bootstrap_admin.py` (secure environment-driven initial admin setup).
- **`backend/tests/`**: `conftest.py`, `test_registration_engine.py`, `test_admin_management.py`.
- **`backend/config/`**: `settings.py`.

### 2.3 `database/`
- **`database/schema.sql`**: Authoritative MySQL 8 DDL matching `docs/database_schema.md`.
- **`database/seed_data.sql`**: Non-production sample event, approved FAQ entries, and initial coordinator account template for local academic testing.

### 2.4 `docs/`
- Authoritative Phase 1 architecture, database, API, AI prompt, structure, and decision records guiding Phase 2+ implementation.
