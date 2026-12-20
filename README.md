# Project DARKMATTER — Corporate Data Leakage & Governance Intelligence Engine

> **LAB / FICTIONAL DATA ONLY** — Prototype built strictly with fictional company, employee, asset, and vendor data. No real corporate, customer, or personal records are present.

---

## Problem Statement

Security and governance teams often struggle with high-volume data-loss alerts that treat every large export or external transfer as a policy violation. Without context—such as approved audit windows, valid vendor contracts, role entitlements, or data ownership completeness—analysts face severe alert fatigue and cannot easily explain *why* an event is permitted, suspicious, or lacks sufficient evidence.

**Project DARKMATTER** solves this by evaluating corporate data movement activities against versioned governance rules, approvals, vendor lifecycles, and ownership records to classify events accurately into `permitted`, `likely_violation`, `needs_review`, or `insufficient_evidence` with transparent six-question explanations.

---

## Product Overview

Project DARKMATTER is an end-to-end governance intelligence workspace that combines:
- Deterministic, precedence-ordered **Decision Engine** (`backend/app/decision_engine.py`) computed directly from relational records.
- **10 integrated governance modules** in a React + TypeScript interface.
- **Secure RBAC & Initial Administrator Bootstrap** with PBKDF2-HMAC-SHA256 password hashing, JWT authentication, and immutable audit logging.

---

## Key Implemented Features

1. **Executive Governance Dashboard** — Real-time metrics with exact parity to the Activity Explorer (`permitted`, `likely_violation`, `needs_review`, `insufficient_evidence`).
2. **Searchable Activity Explorer & Six-Question Investigation Drawer** — Inspects *Who, What, When, Where, Why/Context, and Confidence/Uncertainty* for every activity.
3. **Employee & Department Access Map** — Visualizes department, role baseline, and asset access patterns.
4. **Third-Party Vendor Exposure & Lifecycle Tracking** — Tracks contract dates, Data Sharing Agreements (DSAs), approved workspaces, and valid contract extensions (`extension_record`).
5. **Shadow AI Governance** — Identifies unapproved external AI uploads (`P-001`) versus approved enterprise AI tools.
6. **Data Ownership & Custodian Identification** — Explicitly surfaces missing or conflicting ownership as `Unresolved` (never invented).
7. **Versioned Policy Rule Library & Live Re-Evaluation** — Create, toggle, or update versioned rules (`GET/POST/PUT /api/policies`) and re-evaluate all activities live (`POST /api/policies/re-evaluate`).
8. **Data Movement Graph & Risk Propagation** — Cytoscape.js lineage graph built strictly from recorded database rows and `source_record_id` references.
9. **Governance Case Management** — Case triage, analyst notes, mandatory `closure_reason` enforcement, and non-destructive reviewer overrides preserving original engine decisions.
10. **Reports, Safe Ingestion, Retention & Admin User Management** — Export Executive & Case reports (`PDF`, `DOCX`, `HTML`), inspect immutable audit logs, safely ingest CSV/JSON batches (binary/formula neutralization + separated `raw_activity_imports` staging), manage data retention, and administer RBAC accounts (`admin`, `reviewer`, `analyst`, `read_only`).

---

## Architecture Overview

- **Monolithic Client-Server Design:** React 18 SPA (`frontend/`) communicates with FastAPI (`backend/app/`) over `/api/*` via Bearer JWT tokens.
- **Seed & Evaluation Pipeline:** On first startup, `seed_loader.py` loads the fictional CSV/JSON fixtures from `seed/` without creating default auth accounts, then `decision_engine.py` evaluates activities and `graph_builder.py` constructs recorded lineage edges.
- **Documentation:** See [docs/ER_DIAGRAM.md](docs/ER_DIAGRAM.md), [docs/DECISION_SPECIFICATION.md](docs/DECISION_SPECIFICATION.md), [docs/SCOPE_AND_REQUIREMENTS.md](docs/SCOPE_AND_REQUIREMENTS.md), [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [docs/TEST_RESULTS_AND_DEFECT_LOG.md](docs/TEST_RESULTS_AND_DEFECT_LOG.md), and [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md).

---

## Technology Stack

- **Backend:** Python 3.13, FastAPI 0.115.6, SQLAlchemy 2.0.36, Pydantic 2.10 / pydantic-settings 2.7, PyJWT 2.10.1, ReportLab 4.2.5, python-docx 1.1.2, psycopg[binary] 3.2.3
- **Frontend:** React 18.3, TypeScript 5.7, Vite 6.0, Recharts 2.15, Cytoscape 3.30, Lucide React
- **Database:** SQLite default (`backend/darkmatter.db`, gitignored) or PostgreSQL 16 via `docker-compose.yml`
- **Tests:** `pytest` + FastAPI `TestClient`

---

## Directory Structure

```text
DARKMATTER/
├── .env.example                 # Environment template (placeholders only)
├── .gitignore                   # Excludes .env, *.db, .venv, node_modules, dist, keys, logs
├── docker-compose.yml           # Optional PostgreSQL 16 service
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── auth.py              # PBKDF2-HMAC-SHA256 hashing, JWT, RBAC & admin bootstrap
│   │   ├── bootstrap_admin.py   # One-time CLI initial administrator creator
│   │   ├── config.py            # Settings & fail-closed production secret/CORS checks
│   │   ├── database.py          # SQLAlchemy engine & sessions
│   │   ├── decision_engine.py   # Context-aware 5-tier precedence evaluator
│   │   ├── graph_builder.py     # Lineage edge builder from recorded rows
│   │   ├── main.py              # FastAPI app, CORS, lifespan bootstrap
│   │   ├── models.py            # ORM models
│   │   ├── reports.py           # PDF/DOCX/HTML report generators
│   │   ├── schemas.py           # Pydantic request/response models
│   │   ├── seed_loader.py       # Fictional CSV/JSON fixture loader & safe ingestion
│   │   └── routers/             # auth, dashboard, activities, governance, policies, cases, reports
│   └── tests/
│       ├── conftest.py
│       ├── test_api_integration.py
│       └── test_decision_engine.py
├── docs/                        # Architecture, ER diagram, decision spec, test log, user guide
├── frontend/
│   ├── package.json
│   ├── package-lock.json
│   └── src/
│       ├── App.tsx              # Login / First-time Admin Bootstrap & workspace shell
│       ├── api.ts
│       ├── components/
│       └── pages/
└── seed/                        # Fictional lab CSV/JSON datasets & generate_seed.py
```

---

## Installation Instructions

### Prerequisites
- Python `3.11+` (verified on Python `3.13.15`)
- Node.js `20+` and `npm`
- Optional: Docker (for PostgreSQL)

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
```

---

## Environment Configuration

Copy `.env.example` to `.env` in the repository root (`.env` is gitignored):

```powershell
Copy-Item .env.example .env
```

- **Development (`ENVIRONMENT=development`):** Uses local SQLite (`backend/darkmatter.db`) by default and allows explicit localhost CORS origins.
- **Production (`ENVIRONMENT=production`):** Requires `DARKMATTER_JWT_SECRET` to be a strong 32+ character secret (development defaults are rejected), forbids `DARKMATTER_DEBUG=true`, and rejects wildcard `*` CORS origins.

---

## Database Setup & Demo Data

On first backend startup, SQLAlchemy creates tables via `Base.metadata.create_all` and `seed_loader.py` idempotently loads all fictional datasets from `seed/` (6 departments, 8 roles, 30 employees, 25 data assets, 5 vendors, 10 policies, and 100 activities) without creating any default user accounts.

*(Optional PostgreSQL via Docker)*:
```powershell
# Ensure DARKMATTER_PG_PASSWORD is set in .env
docker compose up -d
$env:DARKMATTER_DATABASE_URL="postgresql+psycopg://darkmatter:<your-pg-password>@localhost:5432/darkmatter"
```

---

## Initial Administrator Bootstrap & User Creation

No hardcoded administrator or default RBAC passwords exist in the codebase. Create your first administrator using **any one** of these methods (each enforces one-time creation and refuses once an admin exists):

1. **First-Run Web Setup UI:** Start the backend and frontend, open `http://localhost:5173`, and complete the **Create Initial Administrator** form shown when no admin exists yet.
2. **One-Time Interactive CLI:**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.bootstrap_admin
   ```
3. **One-Time Environment Variables:** Set `INITIAL_ADMIN_USERNAME` and `INITIAL_ADMIN_PASSWORD` locally on first startup. After the initial admin is created, `SystemSetting(initial_admin_bootstrapped=true)` disables further env bootstrapping. Remove the env vars after initialization.

### Creating Additional Users
Once signed in as Administrator:
- **Via UI:** Open **Reports & Audit Ops** → **Administrator User Management** to create `analyst`, `reviewer`, `read_only`, or additional `admin` accounts and toggle active status.
- **Via API:** `POST /api/auth/users` (Administrator token required).

---

## Development & Testing Instructions

### Run Development Servers
```powershell
# Terminal 1 (Backend)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend)
cd frontend
npm run dev
```

### Run Automated Tests & Frontend Build
```powershell
# Backend unit, integration & security tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend typecheck & production build
cd frontend
npm run build
```

---

## Security Considerations

- **No Hardcoded Auth Credentials:** Default RBAC credentials have been removed from backend seeding, frontend UI, and docs.
- **Fail-Closed Production Validation:** `Settings.validate_runtime_security` refuses startup in `ENVIRONMENT=production` if `DARKMATTER_JWT_SECRET` is weak/default, `DARKMATTER_DEBUG=true`, or `DARKMATTER_CORS_ORIGINS` contains `*`.
- **Password & Token Security:** PBKDF2-HMAC-SHA256 (`310,000` iterations, random per-user salt) with constant-time comparison and HS256 JWTs.
- **Server-Side RBAC & Audit Logging:** Every mutation and export checks role permissions via `require_roles(...)` and logs actions to `audit_logs` without exposing passwords.
- **Safe CSV/JSON Ingestion:** Rejects binary files (`MZ`, ELF, ZIP/PDF magic headers) and neutralizes script tags and spreadsheet formula prefixes (`=`, `+`, `-`, `@`).

---

## Screenshots

_Screenshots are not included in this repository upload yet. Add screenshots under `docs/screenshots/` when captured:_
- `[Placeholder] Initial Administrator Setup & Login`
- `[Placeholder] Executive Governance Dashboard`
- `[Placeholder] Activity Explorer & Six-Question Investigation Drawer`
- `[Placeholder] Data Movement Graph & Case Management`

---

## Known Limitations

1. Telemetry ingestion operates on batch CSV/JSON uploads rather than streaming enterprise SIEM/CASB webhooks.
2. Uses `Base.metadata.create_all` rather than Alembic migrations; schema upgrades on existing DBs require migration scripts or re-initialization.
3. Authentication uses local PBKDF2 accounts rather than enterprise OIDC/SAML SSO.
4. No frontend unit test runner (`vitest`) is configured; frontend verification consists of `tsc -b && vite build`.

---

## Roadmap (Planned / Not Yet Implemented)

- Add Alembic database migrations.
- Add automated frontend component and Playwright E2E tests.
- Add streaming SIEM/CASB connector adapters and OIDC/SAML SSO support.

---

## License

No open-source license (`LICENSE` file) has been selected or added to this repository yet. All rights reserved by the repository owner pending explicit license selection.

---

## Endpoint Product Transformation (Windows Service + Desktop App + LAN HTTPS)

DARKMATTER now includes an installable Windows endpoint monitoring and governance architecture alongside the centralized web console:

- **Windows Background Service (`endpoint-agent/DarkMatter.Endpoint.Service`)**: `.NET 8` Windows Worker Service collecting file-system metadata (`FileActivityCollector`), removable USB media transfers (`RemovableMediaCollector`), and monitored egress/AI process context (`ProcessContextCollector`) into a DPAPI-protected local SQLite FIFO queue (`%ProgramData%\DARKMATTER\Agent\agent.db`), syncing over HTTPS with deduplication and exponential backoff.
- **Windows Desktop Endpoint Client (`endpoint-agent/DarkMatter.Endpoint.Desktop`)**: Standalone WPF desktop application communicating strictly over ACL-restricted Named Pipe `\\.\pipe\DarkMatterAgentIpc` for enrollment, identity/health display, and controlled server reconnect.
- **Endpoint Management & Live Telemetry Correlation**: Administrator console **Endpoint Fleet** tab (`EndpointsPage.tsx`), single-use enrollment tokens, endpoint disable/revocation, clear `endpoint_telemetry` vs. `seed_demo` labeling, endpoint nodes in `GraphPage.tsx`, and Endpoint Fleet PDF/DOCX/HTML exports.
- **Deployment & Documentation**:
  - [Architecture & Transformation Design](docs/ARCHITECTURE_TRANSFORMATION.md)
  - [Deployment, Installers & Two-Computer Guide](docs/DEPLOYMENT_AND_TWO_COMPUTER_GUIDE.md)
  - [Telemetry, Data Minimization & Privacy Spec](docs/TELEMETRY_AND_PRIVACY_SPEC.md)
  - Deployment scripts under `deploy/` (`deploy/certs/`, `deploy/postgres/`, `deploy/server/`, `deploy/endpoint/`).

### Running Endpoint Tests & Packaging
```powershell
# Python backend + endpoint integration tests (23 tests)
cd D:\DARKMATTER\backend
.\.venv\Scripts\python.exe -m pytest -v

# .NET 8 endpoint service, IPC, collector & DPAPI tests (5 tests)
cd D:\DARKMATTER\endpoint-agent
dotnet test DarkMatter.Endpoint.Tests\DarkMatter.Endpoint.Tests.csproj -v normal

# Frontend TypeScript & Vite production build
cd D:\DARKMATTER\frontend
npm run build
```
