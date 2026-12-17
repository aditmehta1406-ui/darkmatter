# User Guide — Project DARKMATTER

## Initial Administrator Setup & Signing In
1. On first startup, create the initial Workspace Administrator account via **one** of:
   - The first-run **Create Initial Administrator** screen in the web UI (`http://localhost:5173`),
   - The CLI utility (`python -m app.bootstrap_admin` in `backend/`), or
   - Local environment variables (`INITIAL_ADMIN_USERNAME` and `INITIAL_ADMIN_PASSWORD`) on initial startup.
2. Sign in at `http://localhost:5173` using your configured administrator credentials.
3. Open **Reports & Audit Ops** → **Administrator User Management** to create additional RBAC accounts (`admin`, `reviewer`, `analyst`, `read_only`).

## Core Investigation Workflow
1. Start on **Executive Dashboard** to inspect decision state totals, department exposure, external destinations, and vendor risks. Click any state KPI card to jump straight to filtered events in **Activity Explorer**.
2. In **Activity Explorer**, filter by user, department, asset, destination, action, date range, or decision state. Click any row to open the **Six-Question Investigation Drawer**.
3. Check **Third-Party Exposure**, **Shadow AI Governance**, **Data Ownership**, and **Access Map** for specialized governance views.
4. Open **Policy Rule Library** to toggle or edit policies (e.g., disable `P-001`) and observe live version increments and re-evaluated activity counts.
5. Inspect **Data Movement Graph** to trace recorded relationships and click any edge to view its exact `source_record_id` and `source_table`.
6. Use **Case Management** to escalate an activity, add notes, attach approvals/corrective actions, record a non-destructive reviewer override, or close with a mandatory closure reason.
7. Open **Reports & Audit Ops** to export Executive Summary or Case Reports (PDF, DOCX, HTML), inspect the Audit Log, upload CSV/JSON batches, configure retention, or manage RBAC user accounts.
