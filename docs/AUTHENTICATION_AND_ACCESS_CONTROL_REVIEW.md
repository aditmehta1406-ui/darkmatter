# DARKMATTER — Authentication & Access Control Review

## 1. Existing Authentication Architecture

DARKMATTER uses two completely separated authentication planes:

1. **Web Governance Console Authentication (`backend/app/auth.py`, `backend/app/routers/auth_router.py`, `frontend/src/api.ts`, `frontend/src/App.tsx`)**
   - **Password Storage**: Per-user salted `PBKDF2-HMAC-SHA256` (`310,000` iterations via `hash_password` / `verify_password` in `backend/app/auth.py`; constant-time `hmac.compare_digest`). No plaintext passwords or default credentials exist in source, seed data, or database.
   - **Session Tokens**: Signed `HS256` JWTs (`create_access_token` / `decode_token`, `jwt_expire_minutes = 480`) checked on every protected API call via `get_current_user` (`HTTPBearer`), verifying active account status (`UserAccount.active == True`) in SQLite/PostgreSQL.
   - **First-Time Setup**: Atomic single-admin bootstrap (`bootstrap_initial_admin` using `threading.Lock` + `SystemSetting("initial_admin_bootstrapped")`) exposed via `GET /api/auth/bootstrap-status` and `POST /api/auth/bootstrap-admin` (locked `409 Conflict` once an administrator exists).

2. **Windows Endpoint Agent Authentication (`backend/app/routers/endpoints_router.py`, `endpoint-agent/`)**
   - **One-Time Enrollment**: Admin mints a single-use SHA-256-hashed enrollment token (`POST /api/endpoints/enrollment-tokens`). The endpoint authenticates once at `POST /api/endpoints/enroll` with enrollment token + user credentials and receives an independent device credential (`dkm_ep_...`, stored PBKDF2-hashed in `endpoints.credential_hash`).
   - **Ongoing Background Service Sync**: The Windows Worker Service protects `endpoint_credential` locally using Windows DPAPI (`CredentialProtector.Protect` -> `DataProtectionScope.LocalMachine` in `%ProgramData%\DARKMATTER\Agent\agent.db`) and authenticates `POST /api/endpoints/heartbeat`, `GET /api/endpoints/policy-bundle`, and `POST /api/endpoints/telemetry` via `X-Endpoint-Id` + `X-Endpoint-Token` (`get_authenticated_endpoint`), independent of user login or web passwords.

---

## 2. Changes Made

### Backend (`D:\DARKMATTER\backend\app\`)
- **`schemas.py`**: Added `UserPasswordResetRequest` (`new_password` minimum 10 chars, max 128).
- **`routers/auth_router.py`**:
  - Added `POST /api/auth/logout` (`get_current_user`) to record explicit user logouts in `audit_logs`.
  - Restricted `GET /api/auth/users` to `require_roles(["admin"])` (matching Administrator User Management UI visibility).
  - Normalized login usernames (`strip()`), maintained uniform `401 Invalid username or password` responses on bad/inactive logins.
  - Added self-demotion guard to `PATCH /api/auth/users/{target_username}` (prevents an admin from removing their own `admin` role if no other active administrator exists) and full `before_obj`/`after_obj` audit deltas.
  - Added `POST /api/auth/users/{target_username}/reset-password` (`admin`-only) enforcing `validate_password_strength`, hashing via `hash_password`, and logging `reset_password` without logging plaintext or hashes.
- **`routers/reports_router.py`**: Removed a duplicate `@router.get("/endpoints")` handler definition cleanly.

### Frontend (`D:\DARKMATTER\frontend\src\`)
- **`api.ts`**:
  - Added `ROLE_DESCRIPTIONS` mapping for sidebar role clarity.
  - Validated `getStoredSession()` schema cleanly on parse.
  - Triggered `darkmatter:unauthorized` session clear on `401` inside `apiDownload()` as well as `apiFetch()`.
- **`App.tsx`**:
  - Added startup session verification against `GET /api/auth/me` so valid sessions persist seamlessly across browser refreshes and synchronize display name/role without re-prompting, while expired tokens or disabled accounts immediately redirect to Login without rendering an error shell.
  - Updated `logout()` to call `POST /api/auth/logout`, clear `localStorage`, and reset UI tab/password state cleanly.
  - Refined Login and First-Time Admin Bootstrap guidance (clear non-credential instructions, `autoComplete`, inline validation, trimming, and sidebar role permissions summary).
- **`pages/ReportsOpsPage.tsx`**:
  - Added per-user inline Role assignment `<select>` (`PATCH /api/auth/users/{username}`).
  - Added Administrator **Reset Password** workflow (`POST /api/auth/users/{username}/reset-password`) clearing temporary password input state immediately after submit.
  - Added **Account & Auth Events** filter toggle (`login`, `logout`, `bootstrap_admin`, `create_user`, `update_user`, `reset_password`) in the Audit Log table.

### Tests (`D:\DARKMATTER\backend\tests\`)
- Added `test_auth_access_control.py` covering login/logout/session validation, expired JWTs, uniform error handling, 4-role RBAC permission matrix, admin user creation/role update/password reset/audit sanitization, disabled-account revocation, and independent endpoint device authentication.

---

## 3. User-Role Permission Matrix

| Capability / Endpoint Scope | Admin | Reviewer | Analyst | Read-only | Enforcement Basis |
|---|---|---|---|---|---|
| Sign In, Sign Out, `/api/auth/me` | Allowed | Allowed | Allowed | Allowed | Implemented and tested (`auth_router.py`, `App.tsx`) |
| Dashboards, Explorer, Ownership, Graph, Audit Logs, Exports | Allowed | Allowed | Allowed | Allowed | Implemented and tested (`get_current_user` across read GETs & `reports_router.py`) |
| Activity Ingestion (`POST /api/activities/import`) | Allowed | Allowed | Allowed | Blocked (`403`) | Implemented and tested (`activities_router.py`, `ReportsOpsPage.tsx`) |
| Case Creation, Notes & Triage (`POST/PATCH /api/cases*`) | Allowed | Allowed | Allowed | Blocked (`403`) | Implemented and tested (`cases_router.py`, `CasesPage.tsx`) |
| Manual Decision Re-Evaluation (`POST /api/policies/re-evaluate`) | Allowed | Allowed | Allowed | Blocked (`403`) | Implemented and tested (`policies_router.py`, `PoliciesPage.tsx`) |
| Reviewer Case Override (`POST /api/cases/{id}/override`) | Allowed | Allowed | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`cases_router.py`, `CasesPage.tsx`) |
| Vendors, Grants & Approvals (`POST/PUT/PATCH /api/vendors*`, `/api/approvals*`) | Allowed | Allowed | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`governance_router.py`, `ThirdPartyPage`) |
| Policies Create/Edit/Toggle (`POST/PUT /api/policies*`) | Allowed | Allowed | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`policies_router.py`, `PoliciesPage.tsx`) |
| User Management (`GET/POST/PATCH /api/auth/users*`, Password Reset) | Allowed | Blocked (`403`) | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`auth_router.py`, `ReportsOpsPage.tsx`) |
| Role Entitlement & Baseline Config (`POST/PUT /api/roles*`) | Allowed | Blocked (`403`) | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`governance_router.py`, `AccessMapPage`) |
| Retention Policy (`PUT /api/activities/retention`) | Allowed | Blocked (`403`) | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`activities_router.py`, `ReportsOpsPage.tsx`) |
| Endpoint Tokens & Device Control (`enrollment-tokens`, `disable`, `enable`, `revoke`) | Allowed | Blocked (`403`) | Blocked (`403`) | Blocked (`403`) | Implemented and tested (`endpoints_router.py`, `EndpointsPage.tsx`) |

*(Note: Frontend UI disables or hides restricted controls per `userRole`, and every mutation route independently enforces server-side RBAC via `require_roles(...)`.)*

---

## 4. Endpoint Authentication Architecture

- **Status**: **Implemented and tested.** (Live two-machine physical deployment not re-run in this session; backend HTTP & .NET xUnit pipeline verified locally.)
- **Enrollment**: Requires an admin-issued single-use token (`ETOK-...` stored SHA-256-hashed) plus active user credentials (`POST /api/endpoints/enroll`).
- **Device Identity Separation**: Server generates `EP-<hex>` + `dkm_ep_...` credential stored PBKDF2-hashed (`endpoints.credential_hash`). Web JWTs are rejected on endpoint endpoints (`401`), and endpoint credentials are rejected on web endpoints (`401`).
- **Autonomous Service Operation**: Windows Worker Service persists `endpoint_credential` encrypted via DPAPI `LocalMachine` in SQLite (`LocalTelemetryStore` + `CredentialProtector.cs`) and runs heartbeats, policy sync, and telemetry queue uploads independently of interactive Windows user sign-in or web user password changes.
- **Revocation / Disable Enforcement**: `disable_endpoint` and `revoke_endpoint` immediately cause `/api/endpoints/telemetry` and `/api/endpoints/heartbeat` to return `403 Forbidden`, reject telemetry into `telemetry_ingest_records` (`rejected_revoked`), and instruct `AgentCoordinator` to stop collectors.

---

## 5. Security Controls Retained

- Mandatory JWT authentication across all governance & operational APIs (`401` on missing/expired/invalid tokens).
- No hardcoded passwords, no default seed accounts, and no public self-registration (`bootstrap-admin` permanently locks with `409 Conflict` once initialized).
- `PBKDF2-HMAC-SHA256` (`310,000` iterations, random 16-byte per-user salt) password hashing; passwords and hashes never appear in API responses or `audit_logs`.
- Instant session invalidation when `UserAccount.active` is set to `False` (checked by `get_current_user` on every request).
- Production fail-closed startup guards (`Settings.validate_runtime_security`: rejects dev/weak JWT secret, `DEBUG=true`, or wildcard CORS `*` in `ENVIRONMENT=production`).
- All existing database rows (`100` activities, `6` departments, `8` roles, `30` employees, `25` data assets, `5` vendors, `12` approvals, `10` policies, existing `1` case, and `4` `user_accounts`) preserved untouched in `D:\DARKMATTER\backend\darkmatter.db`.

---

## 6. Tests Executed and Results

| Suite | Command | Result | Status |
|---|---|---|---|
| Backend `pytest` suite | `.\.venv\Scripts\python.exe -m pytest -v` (in `D:\DARKMATTER\backend`) | **33 passed, 0 failed** (`26.91s`) — includes `test_api_integration.py` (7), `test_auth_access_control.py` (4), `test_decision_engine.py` (11), `test_endpoint_models_m1.py` (2), `test_endpoints_m2.py` (2), `test_gap_closure.py` (6), `test_integration_m6_m8.py` (1) | **Implemented and tested.** |
| Frontend TypeScript + Vite Build | `npm run build` (`tsc -b && vite build` in `D:\DARKMATTER\frontend`) | **Succeeded** (`8.87s`, zero TypeScript/build errors) | **Implemented and tested.** |
| .NET 8 Endpoint Agent xUnit Tests | `dotnet test DarkMatter.Endpoint.Tests\DarkMatter.Endpoint.Tests.csproj` | **5 passed, 0 failed, 0 skipped** (`1 s`) | **Implemented and tested.** |
| Live DB & Unauthenticated API Check | `urllib.request` on `http://127.0.0.1:8000` & SQLite count inspection | `/api/health` -> `200 OK`; unauthenticated `/api/auth/users` -> `401`; DB retains `100` activities & all `4` `user_accounts` | **Implemented and tested.** |
| Live Chrome DevTools Browser UI Walkthrough | Browser DevTools MCP (`http://127.0.0.1:5173/`) | Chrome remote debugging (`DevToolsActivePort`) unavailable on host (`ENOENT`) | **Blocked.** (Frontend UI session & user-management behavior verified via `tsc -b && vite build` + backend API integration tests; live DOM click-through **Implemented but not fully verified** / **Blocked** by missing Chrome remote debugging port.) |

---

## 7. Known Limitations

1. **Token Revocation List**: JWT access tokens are stateless up to expiry (`480` minutes), except that disabling an account (`active=false`) revokes access immediately via `get_current_user` DB lookup; individual logout relies on client token discard plus server-side `logout` audit logging.
2. **Browser E2E Automation**: Live headless/DevTools browser click-through was blocked in this environment (`DevToolsActivePort` not open on host Chrome); live UI interactions on `http://127.0.0.1:5173/` should be sanity-checked interactively in Chrome.
3. **Enterprise IdP**: Authentication uses local PBKDF2 accounts rather than OIDC/SAML SSO (out of scope for local offline-capable deployment).

---

## 8. Incomplete Features / Status Summary

| Item | Status | Notes |
|---|---|---|
| Central platform JWT + 4-role RBAC enforcement | **Implemented and tested.** | All routes enforced server-side & UI-aligned. |
| Login, session persistence (`/api/auth/me`), expiry handling & auditable logout | **Implemented and tested.** (Backend + build); **Implemented but not fully verified.** (Live browser refresh click-through) | Backend session checks pass; live Chrome automation blocked by host `DevToolsActivePort`. |
| First-time single-admin bootstrap lock & safety | **Implemented and tested.** | Tested including concurrent bootstrap race guard. |
| Admin user management (create, role assign, enable/disable, password reset, audit filter) | **Implemented and tested.** | Full backend API + audit + UI implemented. |
| Separate Endpoint Agent identity (`enroll`, DPAPI credential, independent telemetry auth, disable/revoke) | **Implemented and tested.** | Verified in both `pytest` (`test_auth_access_control.py`, `test_endpoints_m2.py`) and `.NET` xUnit tests. |
| Multi-machine physical LAN deployment & live browser click-through | **Blocked.** / **Implemented but not fully verified.** | Two-machine physical test not run here; Chrome DevTools remote debugging unavailable on host. |
