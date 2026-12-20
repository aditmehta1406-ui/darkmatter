# DARKMATTER — Deployment, Installation & Two-Computer Guide

This guide covers deploying DARKMATTER across **two physical Windows computers on the same local network (LAN)**:
- **Computer A (Server / Admin Host)**: PostgreSQL 17, FastAPI backend, React Web Console, Local HTTPS TLS certificate.
- **Computer B (Monitored Endpoint)**: Windows Background Service (`DarkMatterEndpointService`) + WPF Desktop Application (`DarkMatter.Endpoint.Desktop.exe`).

No Vercel, public hosting, or cloud services are required.

---

## 1. PostgreSQL Setup (Computer A)
1. Ensure PostgreSQL 17 is installed and running on Computer A (`localhost:5432`).
2. Run the setup helper in PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\DARKMATTER\deploy\postgres\setup_postgres.ps1
   ```
3. Copy `.env.example` to `.env` in `D:\DARKMATTER` and configure:
   ```env
   ENVIRONMENT=production
   DARKMATTER_DEBUG=false
   DARKMATTER_DATABASE_URL=postgresql+psycopg://darkmatter:<your-db-password>@localhost:5432/darkmatter
   DARKMATTER_JWT_SECRET=<random-32+-char-secret>
   DARKMATTER_CORS_ORIGINS=https://<ComputerA-LAN-IP>:8443,https://localhost:8443
   DARKMATTER_SSL_CERTFILE=deploy/certs/out/darkmatter-server.crt
   DARKMATTER_SSL_KEYFILE=deploy/certs/out/darkmatter-server.key
   ```

---

## 2. Backend & Administrator Console Setup (Computer A)
1. Install Python backend dependencies:
   ```powershell
   cd D:\DARKMATTER\backend
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Bootstrap the one-time initial administrator (if no admin exists yet):
   ```powershell
   .\.venv\Scripts\python.exe -m app.bootstrap_admin
   ```
3. Build the React Administrator Web Console production bundle:
   ```powershell
   cd D:\DARKMATTER\frontend
   npm install
   npm run build
   ```

---

## 3. Local HTTPS Certificate Provisioning (Computer A)
1. Generate the local Root CA (`darkmatter-root-ca.cer`) and SAN server certificate matching Computer A's LAN IP and hostname:
   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\DARKMATTER\deploy\certs\generate-local-certs.ps1 -LanIp <ComputerA-LAN-IP>
   ```
2. Trust the Root CA on Computer A (run as Administrator):
   ```powershell
   Import-Certificate -FilePath D:\DARKMATTER\deploy\certs\out\darkmatter-root-ca.cer -CertStoreLocation Cert:\LocalMachine\Root
   ```
3. Allow inbound TCP port `8443` on Computer A's Windows Firewall:
   ```powershell
   New-NetFirewallRule -DisplayName "DARKMATTER HTTPS Server (8443)" -Direction Inbound -Protocol TCP -LocalPort 8443 -Action Allow
   ```

---

## 4. Start the DARKMATTER HTTPS Server (Computer A)
```powershell
powershell -ExecutionPolicy Bypass -File D:\DARKMATTER\deploy\server\start-https-server.ps1 -Port 8443
```
Open the Administrator Web Console on Computer A (or another LAN admin browser) at:
`https://<ComputerA-LAN-IP>:8443`

---

## 5. Build the Windows Endpoint Package / Installer
On a build machine with .NET 8 SDK:
```powershell
powershell -ExecutionPolicy Bypass -File D:\DARKMATTER\deploy\endpoint\build-endpoint-dist.ps1
```
This builds self-contained `win-x64` binaries (`DarkMatter.Endpoint.Service.exe` and `DarkMatter.Endpoint.Desktop.exe`) into `D:\DARKMATTER\dist\endpoint-package\` along with `install-endpoint.ps1`, `uninstall-endpoint.ps1`, and `darkmatter-root-ca.cer` (if generated).
- Optional `.exe` installer: compile `deploy\endpoint\darkmatter-agent.iss` with Inno Setup (`ISCC.exe`) to produce `dist\installer\DarkMatterEndpointSetup-1.0.0-win64.exe`.

---

## 6. Install Endpoint Service & Desktop App (Computer B)
1. Copy `dist\endpoint-package\` to Computer B (e.g. `C:\Temp\darkmatter-endpoint\`).
2. Open an **Administrator PowerShell** on Computer B and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\Temp\darkmatter-endpoint\install-endpoint.ps1
   ```
   This:
   - Imports `darkmatter-root-ca.cer` into Computer B's `Cert:\LocalMachine\Root` store.
   - Installs files into `C:\Program Files\DARKMATTER\Endpoint\`.
   - Registers `DarkMatterEndpointService` (`start= auto`) and configures automatic Windows recovery (`restart/5000/restart/15000/restart/30000`).
   - Starts `DarkMatterEndpointService`.
   - Creates the **DARKMATTER Endpoint Agent** Start Menu shortcut.

---

## 7. Two-Computer Enrollment & Demonstration Workflow
1. On **Computer A**, sign in to `https://<ComputerA-LAN-IP>:8443` as Administrator.
2. Go to **Endpoint Fleet** -> click **Generate Single-Use Token** and copy the `dkm_enr_...` token.
3. On **Computer B**, launch **DARKMATTER Endpoint Agent** from the Start Menu.
4. Enter:
   - Server URL: `https://<ComputerA-LAN-IP>:8443`
   - Optional Cert SHA-256 Thumbprint (if Root CA was not imported)
   - Enrollment Token (`dkm_enr_...`)
   - User credentials (`username` + `password`)
5. Click **Authenticate & Enroll Endpoint**.
6. Confirm Computer B appears as `active` / `healthy` under **Endpoint Fleet** on Computer A.
7. Trigger a supported endpoint activity on Computer B (e.g., create/save a file in `Documents` or copy a file to a USB drive).
8. Confirm the event appears in **Activity Explorer** tagged `LIVE (<DeviceName>)`, evaluated by the deterministic Decision Engine, and traceable in **Data Movement Graph**, **Case Management**, and **Reports**.

---

## 8. Upgrade & Uninstall
- **Upgrade**: Re-run `install-endpoint.ps1` as Administrator on Computer B; it safely stops the running service, replaces binaries, and restarts the service while preserving `%ProgramData%\DARKMATTER\Agent\agent.db`.
- **Uninstall**:
  ```powershell
  powershell -ExecutionPolicy Bypass -File "C:\Program Files\DARKMATTER\Endpoint\uninstall-endpoint.ps1"
  ```
  Pass `-PurgeLocalData` to also delete `%ProgramData%\DARKMATTER\Agent`.

---

## 9. Troubleshooting
| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| Desktop UI shows **Monitoring Unavailable — Background Service Unreachable** | `DarkMatterEndpointService` is stopped or not installed | Run `Get-Service DarkMatterEndpointService` and `Start-Service DarkMatterEndpointService` as Administrator |
| Enrollment fails with TLS/SSL error | Local Root CA not trusted on Computer B | Import `darkmatter-root-ca.cer` into `Cert:\LocalMachine\Root` OR paste `server_thumbprint.txt` into the Desktop App |
| Endpoint shows **Offline** in Console | Network unreachable or Computer B powered off > `DARKMATTER_ENDPOINT_OFFLINE_SECONDS` (180s) | Check LAN connectivity & firewall port 8443; events remain safely queued in `agent.db` |
| Telemetry returns HTTP `403` | Endpoint was disabled or revoked by Administrator | Re-enable in Console (if disabled) or re-enroll with a new token (if revoked) |
| Server refuses startup in `ENVIRONMENT=production` | Default dev JWT secret or `DEBUG=true` | Set a unique 32+ char `DARKMATTER_JWT_SECRET` and `DARKMATTER_DEBUG=false` in `.env` |
