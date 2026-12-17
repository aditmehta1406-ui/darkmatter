# Test Results & Defect Log — Project DARKMATTER

## 1. Automated Test Execution Summary
- **Backend Unit & Integration Suite (`pytest -v`)**: **15 passed, 0 failed** (10.76s).
  - `tests/test_decision_engine.py` (11 tests):
    - `test_seed_counts_and_formats` — PASS (100 activities, 3 mixed timestamp formats, 25 assets, 2 missing owner, 1 conflicting owner)
    - `test_scenario_approved_vendor_share` — PASS (`ACT-001` permitted with `APP-001` evidence)
    - `test_scenario_shadow_ai_violation` — PASS (`ACT-041` likely_violation under `P-001`)
    - `test_scenario_finance_admin_audit_window_permitted` — PASS (`ACT-066` permitted under `APP-AUDIT-FIN`)
    - `test_scenario_vendor_lifecycle_and_valid_extension` — PASS (`ACT-059` flagged `P-003`; `ACT-004` with `VND-002` extension permitted)
    - `test_scenario_duplicate_data_exposure` — PASS (`ACT-081` correlated across >=3 locations under `P-010`)
    - `test_missing_and_conflicting_owner_never_invented` — PASS (`ACT-094` and `ACT-097` display `Unresolved`)
    - `test_expired_approval_treated_as_no_approval` — PASS (`ACT-051` referencing `APP-EXP-001` flagged as violation)
    - `test_six_questions_and_minority_violations` — PASS (25/100 violations; all 6 headings present)
    - `test_disable_p001_changes_outcomes` — PASS (disabling `P-001` flips `ACT-041` out of `likely_violation`, dropping count from 25 to 15)
    - `test_graph_edges_strictly_from_recorded_rows` — PASS (every edge carries `source_record_id` and valid `source_table`)
  - `tests/test_api_integration.py` (4 tests):
    - `test_rbac_enforcement_and_audit_logs` — PASS (`readonly` blocked with 403 on mutations; audit log captures login)
    - `test_dashboard_matches_explorer_counts` — PASS (dashboard totals match explorer totals per state = 100)
    - `test_case_workflow_override_and_exports` — PASS (case creation, note, mandatory closure reason 400 check, non-destructive reviewer override, PDF/DOCX/HTML exports)
    - `test_safe_upload_validation_and_malformed_handling` — PASS (binary `MZ` header rejected; malformed + duplicate rows handled cleanly)
- **Frontend Build (`tsc -b && vite build`)**: **PASS** (0 TypeScript or bundling errors).
- **Live Server & Proxy Verification (`http://127.0.0.1:5173`)**: **PASS**
  - `/api/health`: `200 OK`
  - `/api/dashboard/summary`: `{'permitted': 45, 'likely_violation': 25, 'needs_review': 20, 'insufficient_evidence': 10}`
  - `/api/policies`: `10` policies
  - `/api/graph`: `235` recorded edges

## 2. Defect Log
| ID | Description | Resolution | Status |
| :--- | :--- | :--- | :--- |
| DEF-001 | Duplicate exposure test activities (`ACT-081`..`ACT-090`) initially carried standard storage approvals (`APP-006`/`007`/`008`), causing Precedence Step 2 to mark them `permitted` before `P-010` (`needs_review`). | Removed blanket storage approval refs on multi-location sprawl events in `seed/generate_seed.py` so `P-010` evaluates them as `needs_review` with correlated location evidence. | Closed |
| DEF-002 | Interactive Chrome DevTools UI check could not attach because Chrome remote debugging (`DevToolsActivePort`) was not active on host. | Verified React TypeScript compilation, Vite production bundle, and live Vite-to-FastAPI proxy endpoints directly via HTTP smoke checks; manual browser walkthrough pending user opening `http://127.0.0.1:5173/`. | Open (Env) |
