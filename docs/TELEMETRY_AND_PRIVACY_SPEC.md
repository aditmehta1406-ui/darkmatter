# Telemetry, Data Minimization & Security Specification

## 1. End-to-End Telemetry Pipeline
```
Windows Endpoint (FileSystemWatcher / RemovableDrive / ProcessContext)
  -> DarkMatter.Endpoint.Service (DPAPI-protected SQLite FIFO queue in %ProgramData%\DARKMATTER\Agent\agent.db)
  -> HTTPS (TLS + X-Endpoint-Id + PBKDF2-verified X-Endpoint-Token)
  -> FastAPI /api/endpoints/telemetry (Validation + Revocation Check + Deduplication on (endpoint_id, event_id))
  -> PostgreSQL / SQLite (TelemetryIngestRecord + Activity[data_source='endpoint_telemetry'])
  -> Deterministic Decision Engine (evaluate_activity) + Graph Builder (rebuild_lineage_edges)
  -> Activity Explorer, Data Movement Graph, Case Management & Reports
```

## 2. Implemented Collectors & Collected Fields
DARKMATTER strictly collects **metadata only**. It NEVER collects file contents, passwords, keystrokes, screenshots, or full browser history.

| Collector | Mechanism | Metadata Collected | Purpose |
| :--- | :--- | :--- | :--- |
| `DarkMatter.FileActivityCollector` | `FileSystemWatcher` on user `Documents`, `Desktop`, `Downloads` | `event_id`, UTC `timestamp`, `action` (`create`/`modify`/`rename`/`delete`), `file_name`, `file_path`, `bytes`, local `SHA-256` digest (`<=50MB`), `user_context` | Correlate corporate asset hashes/names and detect unusual movement |
| `DarkMatter.RemovableMediaCollector` | `DriveInfo` (`DriveType.Removable`) + `FileSystemWatcher` | `mount` / `transfer` events, `file_name`, `file_path`, `bytes`, `SHA-256`, `destination_hint=DEST-USB-REMOVABLE` | Detect copying files to external USB media |
| `DarkMatter.ProcessContextCollector` | `System.Diagnostics.Process` delta & browser title keyword match | Monitored egress tool binary (`rclone`, `winscp`, `filezilla`, `scp`, `dropbox`, `onedrive`) or monitored destination keyword (`ChatGPT`, `Claude`, `WeTransfer`, `Dropbox`) | Detect unapproved AI/cloud egress context without keylogging or URL scraping |

## 3. Security Controls
- **Authentication**: One-time SHA-256 hashed enrollment token (`dkm_enr_*`) + RBAC user authentication -> issues per-endpoint secret (`dkm_ep_*`) stored PBKDF2-hashed on the server and DPAPI-encrypted on the endpoint.
- **Revocation**: Revoking an endpoint in the Administrator Console immediately blocks `/api/endpoints/heartbeat` and `/api/endpoints/telemetry` with HTTP `403` and logs `rejected_revoked`.
- **IPC (`\\.\pipe\DarkMatterAgentIpc`)**: Protected with `PipeSecurity` ACLs (`SYSTEM`, `Administrators`, `Authenticated Users`) and strict command allowlist (`GetStatus`, `ConfigureServer`, `Enroll`, `Reconnect`, `TriggerSync`). Ordinary users cannot disable monitoring, edit organizational policies, or execute commands via IPC.
- **Administrator Disable/Revoke**: Administrators can pause monitoring (`POST /api/endpoints/{id}/disable`) or permanently revoke an endpoint (`POST /api/endpoints/{id}/revoke`), audited in `audit_logs`.
