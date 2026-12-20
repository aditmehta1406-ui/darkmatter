# Project DARKMATTER — Endpoint Product Transformation Architecture & Design

Baseline inspected: repository `D:\DARKMATTER`, branch `main`, commit `dca0fcd7a23b289f04ce11eacb4acdd65fd61af0`.

---

## 1. Current Architecture Assessment

At baseline commit `dca0fcd`, DARKMATTER is a single-host governance prototype consisting of:
- **Backend (`D:\DARKMATTER\backend`)**: Python 3.13 + FastAPI + SQLAlchemy (`darkmatter.db` SQLite default, PostgreSQL-compatible via `psycopg`), deterministic 5-precedence `decision_engine.py`, `graph_builder.py`, `reports.py` (PDF/DOCX/HTML), PBKDF2-HMAC-SHA256 user auth + JWT (`auth.py`), one-time `bootstrap_admin.py`, and 4 RBAC roles (`admin`, `reviewer`, `analyst`, `read_only`).
- **Seed Data (`D:\DARKMATTER\seed`)**: 100 fictional activities (`activities.csv`), 25 assets, employees, departments, roles, vendors, destinations, 10 policies (`P-001`..`P-010`), and approvals.
- **Frontend (`D:\DARKMATTER\frontend`)**: React 18 + TypeScript + Vite SPA with 10 tabs (`DashboardPage`, `ExplorerPage`, `AccessMapPage`, `ThirdPartyPage`, `ShadowAiPage`, `OwnershipPage`, `PoliciesPage`, `GraphPage`, `CasesPage`, `ReportsOpsPage`).
- **Baseline Tests**: 18 `pytest` tests (`test_decision_engine.py`, `test_api_integration.py`) passing; `vite build` succeeds.

### Key Architectural Gaps Identified
1. **No endpoint presence**: All activities originate from static CSV/JSON files (`seed/` or manual admin upload).
2. **No endpoint identity or enrollment lifecycle**: `UserAccount` has no device model, enrollment tokens, per-endpoint secrets, heartbeat/health, or revocation state.
3. **No Windows background monitoring service or local queue**: Zero OS-level file/removable-media/process metadata collection.
4. **No separate Windows desktop endpoint application**: Only the administrator/analyst React web console exists.
5. **No named-pipe IPC (`\\.\pipe\DarkMatterAgentIpc`)**: No local desktop-to-service communication channel.
6. **No LAN HTTPS setup or endpoint sync API**: Backend runs plain HTTP on loopback by default.
7. **Seed vs. Real Telemetry separation**: `Activity` and `LineageEdge` lack `data_source`, `endpoint_id`, `event_id` deduplication, or endpoint/process/file metadata fields.

---

## 2. Existing vs. Required Architecture

| Dimension | Baseline (`dca0fcd`) | Target Product Architecture |
| :--- | :--- | :--- |
| **Telemetry Source** | Fictional CSV/JSON imports only | Real Windows `.NET 8` service telemetry + preserved fictional seed datasets (explicitly tagged `seed_demo` vs `endpoint_telemetry`) |
| **Endpoint Interface** | None | Standalone WPF Windows Desktop App (`DarkMatter.Endpoint.Desktop`) communicating over ACL-restricted Named Pipe `\\.\pipe\DarkMatterAgentIpc` |
| **Endpoint Service** | None | Standalone `.NET 8` Windows Worker Service (`DarkMatter.Endpoint.Service`) running as `LocalSystem` or dedicated least-privilege service account with encrypted local SQLite queue |
| **Transport Security** | HTTP on `127.0.0.1:8000` | HTTPS (TLS) with local CA / self-signed SAN certificate provisioning and certificate thumbprint/CA trust on endpoint |
| **Device Identity** | None | `Endpoint` entity (`endpoint_id`, device name, OS, org, agent version, `pending_enrollment`/`active`/`offline`/`disabled`/`revoked`), one-time enrollment tokens, hashed per-endpoint API token |
| **Database** | SQLite `darkmatter.db` | PostgreSQL 17 primary deployment (with non-destructive SQLite schema migration preserved) |
| **Admin Console** | 10 governance tabs | 10 preserved tabs + **Endpoint Management** tab, real vs. seed badges/filters, live endpoint metrics, policy sync metadata |

---

## 3. Missing Components

1. **Backend Data Models & Non-Destructive Migration**: `Organization`, `Endpoint`, `EnrollmentToken`, `EndpointHeartbeat`, `TelemetryBatch`, `TelemetryEventRecord`, `EndpointPolicySync`, plus non-destructive `ALTER TABLE` migration for `activities` (`data_source`, `endpoint_id`, `external_event_id`, `process_name`, `file_path`, `file_hash`, `collection_source`) and `lineage_edges`.
2. **Backend Endpoint & Telemetry APIs**: Enrollment token creation, endpoint registration/enrollment exchange, authenticated heartbeat, batch telemetry ingestion with deduplication & validation, endpoint disable/revoke/reactivate, endpoint policy bundle delivery, and extended dashboard/explorer/report endpoints.
3. **`.NET 8` Windows Worker Service (`endpoint-agent/DarkMatter.Endpoint.Service`)**:
   - File system activity collector (`FileSystemWatcher` on monitored corporate folders)
   - Removable media / USB drive monitor (`DriveInfo` + `FileSystemWatcher` on removable drives)
   - Process / monitored egress application context collector (`System.Diagnostics.Process` metadata + monitored app/window title matching — NO keystrokes, NO file contents, NO screenshots)
   - DPAPI-protected local SQLite event queue + deduplication IDs + backoff retry sync
   - Named-pipe IPC server (`\\.\pipe\DarkMatterAgentIpc`) with Windows ACLs & strict command allowlist
4. **`.NET 8` WPF Desktop Application (`endpoint-agent/DarkMatter.Endpoint.Desktop`)**:
   - Separate employee-facing Windows UI: enrollment wizard, user authentication, local server URL configuration, endpoint & sync health display, offline/unavailable indicator, and read-only policy/monitoring disclosure.
5. **Local HTTPS & Deployment Tooling (`deploy/`)**:
   - Local CA / LAN TLS certificate generator (`New-SelfSignedCertificate` / OpenSSL SAN cert for IP & hostname)
   - PostgreSQL setup scripts & environment config
   - Windows service + desktop MSIX/Inno/PowerShell installer & recovery configuration (`sc.exe failure`)
6. **Frontend Console Extensions**:
   - `EndpointsPage.tsx` (enrollment token generator, fleet status, health, disable/revoke, endpoint activity drill-down)
   - `DashboardPage.tsx`, `ExplorerPage.tsx`, `GraphPage.tsx`, `ReportsOpsPage.tsx` updated for real telemetry + `seed_demo` vs `endpoint_telemetry` filtering.

---

## 4. Database Changes Required (Non-Destructive)

### New Tables
- `organizations`: `org_id`, `name`, `created_at` (seeded with default org `ORG-DEFAULT` so single-org and multi-org deployments work seamlessly).
- `enrollment_tokens`: `token_id`, `org_id`, `token_hash` (SHA-256), `token_prefix`, `intended_device_name`, `created_by`, `expires_at`, `used_at`, `used_by_endpoint_id`, `revoked`.
- `endpoints`: `endpoint_id`, `org_id`, `device_name`, `hostname`, `os_version`, `agent_version`, `enrolled_user`, `enrolled_employee_id`, `status` (`pending_enrollment`, `active`, `offline`, `disabled`, `revoked`), `monitoring_status` (`healthy`, `degraded`, `paused`, `unavailable`, `disabled`), `sync_status` (`synced`, `pending`, `error`, `offline`), `credential_hash` (PBKDF2/HMAC-SHA256), `credential_prefix`, `last_seen_at`, `last_sync_at`, `enrolled_at`, `revoked_at`, `revoked_by`, `revoke_reason`, `ip_address`, `metadata_json`.
- `endpoint_heartbeats`: `id`, `endpoint_id`, `recorded_at`, `monitoring_status`, `sync_status`, `queue_depth`, `cpu_pct`, `memory_mb`, `agent_version`, `collector_states_json`, `last_error`.
- `telemetry_ingest_records`: `ingest_id`, `endpoint_id`, `event_id` (unique per endpoint for deduplication), `batch_id`, `received_at`, `event_timestamp`, `event_category`, `validation_status` (`accepted`, `duplicate_skipped`, `rejected_revoked`, `rejected_invalid`), `rejection_reason`, `activity_id` (FK to `activities.activity_id` when accepted), `raw_payload`.

### Non-Destructive Alterations to Existing Tables
Using an idempotent schema migrator (`app/migrations.py`):
- `activities`:
  - `data_source` (`VARCHAR`, default `'seed_demo'`)
  - `endpoint_id` (`VARCHAR`, nullable, indexed)
  - `external_event_id` (`VARCHAR`, nullable, indexed)
  - `process_name` (`VARCHAR`, nullable)
  - `file_path` (`TEXT`, nullable)
  - `file_hash` (`VARCHAR`, nullable)
  - `collection_source` (`VARCHAR`, nullable)
  - `event_category` (`VARCHAR`, nullable)
- `policies`:
  - `department_scope` (`TEXT`, default `'[]'`)
  - `asset_scope` (`TEXT`, default `'[]'`)
  - `endpoint_enforceable` (`BOOLEAN`, default `false`)

All 100 existing seed activities automatically carry `data_source = 'seed_demo'`.

---

## 5. API Changes Required

- **Enrollment & Auth (`/api/endpoints/...`)**:
  - `POST /api/endpoints/enrollment-tokens` (Admin only) — issue single-use, time-bounded enrollment token.
  - `GET /api/endpoints/enrollment-tokens` (Admin only) — list enrollment tokens & status.
  - `POST /api/endpoints/enroll` — authenticates initial user (`username`/`password`) + validates enrollment token + registers endpoint + returns one-time `endpoint_credential` (`dkm_ep_...`).
  - `POST /api/endpoints/heartbeat` (Endpoint auth via `X-Endpoint-Id` + `X-Endpoint-Token`) — updates `last_seen_at`, health, queue depth, returns current endpoint state + active policy sync version.
  - `POST /api/endpoints/telemetry` (Endpoint auth) — validates batch of up to 200 events, enforces active/non-revoked status, deduplicates on `(endpoint_id, event_id)`, correlates file hashes/employees/destinations into `Activity`, runs deterministic `evaluate_activity` + `rebuild_lineage_edges`, returns per-event `accepted`/`duplicate_skipped`/`rejected` status.
  - `GET /api/endpoints/policy-bundle` (Endpoint auth) — delivers non-sensitive endpoint monitoring settings & enabled policy metadata.
  - `GET /api/endpoints` / `GET /api/endpoints/{id}` / `GET /api/endpoints/{id}/activities` (RBAC web users).
  - `POST /api/endpoints/{id}/disable`, `POST /api/endpoints/{id}/enable`, `POST /api/endpoints/{id}/revoke` (Admin only).
- **Existing Endpoints Enhanced (Backwards-Compatible)**:
  - `GET /api/dashboard/summary` — adds `endpoint_stats` (`total`, `active`, `offline`, `disabled`, `revoked`, `healthy_monitoring`), `real_telemetry_count`, `seed_demo_count`.
  - `GET /api/activities` — adds optional `data_source` (`seed_demo` | `endpoint_telemetry`) and `endpoint_id` filters, plus `data_source`, `endpoint_id`, `device_name`, `process_name`, `file_path`, `collection_source` in serialized output.
  - `GET /api/graph` — adds `endpoint` nodes and `endpoint_activity` edges strictly from stored `Activity.endpoint_id` rows.
  - `GET /api/reports/endpoints` — endpoint fleet & telemetry health report (PDF/DOCX/HTML).

---

## 6. Endpoint Service Design (`.NET 8` Worker Service)

Solution: `D:\DARKMATTER\endpoint-agent\DarkMatter.Endpoint.sln`
Projects:
- `DarkMatter.Endpoint.Shared`: Shared DTOs, IPC contract (`IpcRequest`/`IpcResponse`), config models, validation helpers.
- `DarkMatter.Endpoint.Service`: Windows Worker Service (`Microsoft.Extensions.Hosting.WindowsServices`).
  - **Storage (`LocalTelemetryStore.cs`)**: SQLite (`Microsoft.Data.Sqlite`) stored in `%ProgramData%\DARKMATTER\Agent\agent.db`. Sensitive config (`EndpointCredential`) encrypted via Windows DPAPI (`ProtectedData.Protect(..., DataProtectionScope.LocalMachine)`).
  - **Collectors (Strict Data Minimization)**:
    1. `FileActivityCollector`: `FileSystemWatcher` on configured corporate monitored directories (`Documents`, `Desktop`, `Downloads` by default or policy-configured paths). Records path, filename, size, action, timestamp, user, and local SHA-256 digest (for files <= 50 MB, never reading/sending contents).
    2. `RemovableMediaCollector`: Detects `DriveType.Removable` mounts and monitors file creation/copy onto USB drives (`action="transfer"`, `destination="DEST-USB-REMOVABLE"`).
    3. `ProcessContextCollector`: Tracks newly launched monitored egress/cloud/AI tools (e.g., `rclone`, `curl`, `scp`, `OneDrive`, `Dropbox`, plus window-title keyword matches strictly against policy-listed monitored AI/cloud service names such as `ChatGPT`, `Claude`, `Google Drive`, `WeTransfer` — zero keylogging, zero raw browsing history, zero screenshots).
  - **Sync Worker (`TelemetrySyncWorker.cs`)**: Reads unsent events in FIFO order, posts batches over HTTPS to `/api/endpoints/telemetry`, handles exponential backoff retries on network outage, marks `accepted` / `duplicate_skipped` locally, and sends periodic heartbeats to `/api/endpoints/heartbeat`.
  - **Named-Pipe IPC Server (`NamedPipeIpcServer.cs`)**: Listens on `\\.\pipe\DarkMatterAgentIpc` with `PipeSecurity` allowing `Administrators`, `SYSTEM`, and `Authenticated Users` (strictly read/control-allowlisted actions: `GetStatus`, `ConfigureServer`, `Enroll`, `Reconnect`, `TriggerSync`; **rejects** any attempt by non-admin users to disable monitoring or change org security policies, and never executes shell commands).

---

## 7. Desktop Application Design (`.NET 8` WPF)

Project: `D:\DARKMATTER\endpoint-agent\DarkMatter.Endpoint.Desktop`
- Standalone WPF desktop application installed for end users (`DarkMatter Endpoint Agent`).
- Connects **only** to the local Windows service via `\\.\pipe\DarkMatterAgentIpc` (cannot access service credentials directly, cannot alter organizational policies, cannot execute arbitrary commands).
- Screens / Capabilities:
  1. **Status Overview**: Displays Endpoint ID, Device Name, OS, Authenticated User, Enrolled Organization, Monitoring Health (`Healthy` / `Degraded` / `Unavailable` / `Disabled`), Sync Health (`Synced` / `Offline` / `Queue Depth`), and clear alert banner if the background service is stopped or unreachable.
  2. **Initial Setup & Enrollment Wizard**: Server HTTPS URL input, Certificate Trust verification status, Employee Username & Password, One-Time Enrollment Token -> sends `Enroll` IPC request to service, which performs HTTPS enrollment and stores credential via DPAPI.
  3. **Server Connection & Sync**: Controlled server URL update/reconnect and manual "Sync Now" trigger (only allowed actions).
  4. **Transparency Notice**: Read-only view of what metadata categories are monitored and which organizational policies apply.

---

## 8. Security & Privacy Design

1. **Enrollment & Credential Lifecycle**: Single-use SHA-256 hashed enrollment token + user authentication -> issues unique `endpoint_id` + high-entropy `dkm_ep_*` secret stored PBKDF2-hashed on server and DPAPI-encrypted on endpoint.
2. **Revocation**: Revoked or disabled endpoints receive `403` on `/telemetry` and `/heartbeat`; telemetry is rejected and logged in `telemetry_ingest_records` (`rejected_revoked`).
3. **Transport**: HTTPS with TLS certificate provisioning script (`deploy/certs/generate-local-certs.ps1`) creating a local Root CA + server cert with SAN for IP & hostname; endpoint rejects invalid certs unless explicitly trusted via the organization's local Root CA / configured thumbprint.
4. **IPC Security**: Named pipe `\\.\pipe\DarkMatterAgentIpc` uses explicit `PipeSecurity` ACLs, strict JSON schema deserialization, command allowlist, and role checks; ordinary users cannot disable monitoring or alter policies.
5. **Data Minimization**: No file contents, no keystrokes, no passwords, no screenshots, no arbitrary personal browsing history.

---

## 9. Deployment Design

- `deploy/postgres/setup_postgres.ps1`: Initializes PostgreSQL 17 database and user `darkmatter`.
- `deploy/certs/generate-local-certs.ps1`: Generates local Root CA + LAN server certificate (SAN for Computer A LAN IP + hostname) + exports `.cer` for Computer B trust import.
- `deploy/server/start-server.ps1`: Starts FastAPI over HTTPS (`--ssl-keyfile`, `--ssl-certfile`) serving the built React production bundle (`frontend/dist`) directly or via local reverse proxy so Computer A hosts both API and Web Console on one HTTPS port (`https://<ComputerA-IP>:8443`).
- `deploy/endpoint/install-agent.ps1` & `uninstall-agent.ps1`: Publishes/installs `DarkMatter.Endpoint.Service` as a Windows Service (`sc.exe create`, automatic start, `sc.exe failure` recovery restarts) and installs `DarkMatter.Endpoint.Desktop` shortcut + Start Menu entry, plus Inno Setup script (`deploy/endpoint/darkmatter-agent.iss`) for building a standalone `.exe` installer!

---

## 10. Dependency Map

- M1 (DB Models & Migration) -> M2 (Enrollment & Auth APIs)
- M2 -> M3 (.NET 8 Service & Collectors) & M5 (HTTPS & Sync)
- M3 -> M4 (Named-Pipe IPC & Desktop App)
- M2 + M5 -> M6 (Admin Endpoint UI) & M7 (Explorer/Engine/Graph Integration)
- M6 + M7 -> M8 (Investigations, Policies & Reports)
- M4 + M5 + M8 -> M9 (Installers & Two-Computer Deployment)
- M1..M9 -> M10 (Final Docs, Security Review & Full Validation)
