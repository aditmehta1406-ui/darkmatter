import json
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.decision_engine import evaluate_all_activities
from app.graph_builder import build_graph_payload, rebuild_lineage_edges
from app.migrations import apply_schema_migrations, ensure_gap_closure_updates
from app.models import Activity, Approval, AuditLog, Decision, Employee, Policy, PolicyVersion, Role, Vendor, VendorAccess
from tests.conftest import TEST_USERS


def _login(client, username: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": TEST_USERS[username][2]})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_phase1_distinct_shadow_ai_prompt_events(client, test_db):
    """Phase 1: Distinct 'prompt' action exists alongside 'upload', evaluates under P-001, and handles exemptions & missing context."""
    headers = _login(client, "admin")

    all_acts = client.get("/api/activities", headers=headers).json()
    assert all_acts["total"] == 100

    prompt_res = client.get("/api/activities?action=prompt", headers=headers).json()
    assert prompt_res["total"] >= 7
    assert all(item["action"] == "prompt" for item in prompt_res["items"])

    by_id = {i["activity_id"]: i for i in prompt_res["items"]}
    # Unapproved Shadow AI prompt triggers P-001 likely_violation
    assert by_id["ACT-042"]["decision_state"] == "likely_violation"
    assert by_id["ACT-042"]["policy_id"] == "P-001"
    # Approved Enterprise AI prompt with valid APP-003 is permitted
    assert by_id["ACT-035"]["decision_state"] == "permitted"
    assert "APP-003" in by_id["ACT-035"]["evidence_ids"]

    # Shadow AI governance endpoint exposes action & by_action
    shadow = client.get("/api/shadow-ai", headers=headers).json()
    action_counts = {x["action"]: x["count"] for x in shadow["by_action"]}
    assert action_counts.get("prompt", 0) >= 7
    assert action_counts.get("upload", 0) >= 5
    assert any(ev["activity_id"] == "ACT-042" and ev["action"] == "prompt" for ev in shadow["events"])

    # Ingest a prompt activity with missing destination -> insufficient_evidence (not false violation)
    csv_payload = (
        "activity_id,timestamp,actor_id,action,asset_id,source,destination,bytes,approval_ref,business_purpose\n"
        "ACT-PROMPT-MISS,2026-11-22T11:00:00Z,EMP-007,prompt,ASSET-006,Endpoint,,1500,,Missing AI destination test\n"
    ).encode("utf-8")
    imp = client.post("/api/activities/import", files={"file": ("prompt_test.csv", csv_payload, "text/csv")}, headers=headers)
    assert imp.status_code == 200
    assert imp.json()["import_summary"]["imported"] == 1

    miss_item = client.get("/api/activities?search=ACT-PROMPT-MISS", headers=headers).json()["items"][0]
    assert miss_item["action"] == "prompt"
    assert miss_item["decision_state"] == "insufficient_evidence"


def test_phase2_configurable_role_rules_rbac_validation_and_eval(client, test_db):
    """Phase 2: Admin configures Role classifications & download baseline; non-admin blocked; decisions update; employee roles intact."""
    analyst_h = _login(client, "analyst")
    reviewer_h = _login(client, "reviewer")
    admin_h = _login(client, "admin")

    # Non-admin users cannot modify roles
    assert client.post(
        "/api/roles",
        json={"name": "Rogue Role", "baseline_download_mb": 100, "allowed_classifications": ["Public"]},
        headers=analyst_h,
    ).status_code == 403
    assert client.put(
        "/api/roles/ROLE-FIN-ANALYST",
        json={"name": "Finance Analyst", "baseline_download_mb": 100, "allowed_classifications": ["Public"]},
        headers=reviewer_h,
    ).status_code == 403

    # Reject invalid classifications & negative baseline
    assert client.put(
        "/api/roles/ROLE-FIN-ANALYST",
        json={"name": "Finance Analyst", "baseline_download_mb": 60, "allowed_classifications": ["TopSecret"]},
        headers=admin_h,
    ).status_code == 422
    assert client.put(
        "/api/roles/ROLE-FIN-ANALYST",
        json={"name": "Finance Analyst", "baseline_download_mb": -10, "allowed_classifications": ["Internal"]},
        headers=admin_h,
    ).status_code == 422

    # Record employee role_ids before update
    fin_emps_before = {e.id: e.role_id for e in test_db.query(Employee).filter(Employee.role_id == "ROLE-FIN-ANALYST").all()}
    assert len(fin_emps_before) >= 2

    # Admin updates ROLE-FIN-ANALYST baseline (60 MB -> 200 MB) and allows Restricted
    before_act71 = test_db.query(Decision).filter(Decision.activity_id == "ACT-071").first().state
    assert before_act71 == "needs_review"  # ACT-071 is EMP-003 downloading 145 MB (exceeds 60 MB baseline)

    upd = client.put(
        "/api/roles/ROLE-FIN-ANALYST",
        json={
            "name": "Finance Analyst",
            "description": "Updated baseline for Q4 review",
            "baseline_download_mb": 200,
            "allowed_classifications": ["Public", "Internal", "Confidential", "Restricted"],
        },
        headers=admin_h,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["role"]["baseline_download_mb"] == 200

    test_db.expire_all()
    after_act71 = test_db.query(Decision).filter(Decision.activity_id == "ACT-071").first().state
    assert after_act71 == "permitted"

    # Employee role assignments were NOT silently changed
    fin_emps_after = {e.id: e.role_id for e in test_db.query(Employee).filter(Employee.id.in_(fin_emps_before.keys())).all()}
    assert fin_emps_after == fin_emps_before

    # Audit log recorded the role change
    logs = client.get("/api/audit-logs", headers=admin_h).json()["items"]
    assert any(l["object_type"] == "role" and l["object_id"] == "ROLE-FIN-ANALYST" and l["what"] == "edit" for l in logs)


def test_phase3_vendor_and_approval_configuration(client, test_db):
    """Phase 3: CRUD for vendors, grants, approvals; revoked/expired checks; validation; RBAC; audit logs."""
    analyst_h = _login(client, "analyst")
    admin_h = _login(client, "admin")

    # Analyst cannot create/modify vendors or approvals
    assert client.post(
        "/api/vendors",
        json={"name": "Blocked Vendor", "contract_start": "2026-01-01", "contract_end": "2026-12-31", "dsa_flag": True},
        headers=analyst_h,
    ).status_code == 403
    assert client.post(
        "/api/approvals",
        json={
            "scope": {"vendor_id": "VND-001"},
            "valid_from": "2026-01-01T00:00:00Z",
            "valid_to": "2026-12-31T00:00:00Z",
            "approver": "EMP-016",
            "reason": "Blocked",
        },
        headers=analyst_h,
    ).status_code == 403

    # Invalid vendor dates rejected
    assert client.post(
        "/api/vendors",
        json={"name": "Bad Dates", "contract_start": "2026-12-31", "contract_end": "2026-01-01", "dsa_flag": True},
        headers=admin_h,
    ).status_code == 422

    # Create valid vendor + grant + revoke grant
    v_res = client.post(
        "/api/vendors",
        json={
            "vendor_id": "VND-TEST-99",
            "name": "Test Security Auditor",
            "description": "External pentest partner",
            "contract_start": "2026-01-01",
            "contract_end": "2027-06-30",
            "dsa_flag": True,
            "approved_destinations": ["DEST-VND-001"],
        },
        headers=admin_h,
    )
    assert v_res.status_code == 201, v_res.text

    g_res = client.post(
        "/api/vendors/VND-TEST-99/grants",
        json={"asset_workspace": "SharePoint-Vendor-Bridge", "granted_on": "2026-02-01"},
        headers=admin_h,
    )
    assert g_res.status_code == 201
    gid = g_res.json()["grant_id"]

    rev_res = client.patch(
        f"/api/vendors/grants/{gid}/revoke",
        json={"revoked_on": "2026-11-25"},
        headers=admin_h,
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["revoked_on"] == "2026-11-25"

    # Approval validation: empty scope rejected
    assert client.post(
        "/api/approvals",
        json={
            "scope": {},
            "valid_from": "2026-01-01T00:00:00Z",
            "valid_to": "2027-01-01T00:00:00Z",
            "approver": "EMP-016",
            "reason": "Missing scope",
        },
        headers=admin_h,
    ).status_code == 400

    # Create active approval for ACT-043? Actually import a test activity referencing new approval, then revoke approval
    app_res = client.post(
        "/api/approvals",
        json={
            "approval_id": "APP-TEST-LIFE",
            "scope": {"employee_id": "EMP-008", "destination": "DEST-CLD-BOX", "classifications": ["Confidential"]},
            "valid_from": "2026-11-01T00:00:00Z",
            "valid_to": "2026-12-31T23:59:59Z",
            "approver": "EMP-016",
            "reason": "Approved temporary partner box exchange",
            "status": "active",
            "evidence_refs": ["TICKET-778"],
        },
        headers=admin_h,
    )
    assert app_res.status_code == 201, app_res.text

    csv_payload = (
        "activity_id,timestamp,actor_id,action,asset_id,source,destination,bytes,approval_ref,business_purpose\n"
        "ACT-APPR-CHECK,2026-11-15T10:00:00Z,EMP-008,share,ASSET-005,Vault,DEST-PER-DROPBOX,500000,APP-TEST-LIFE,Scoped check\n"
    ).encode("utf-8")
    # First test with destination outside scope (DEST-PER-DROPBOX vs DEST-CLD-BOX) -> not permitted by out-of-scope approval
    client.post("/api/activities/import", files={"file": ("appr.csv", csv_payload, "text/csv")}, headers=admin_h)
    out_of_scope = client.get("/api/activities?search=ACT-APPR-CHECK", headers=admin_h).json()["items"][0]
    assert out_of_scope["decision_state"] == "likely_violation"

    # Update approval to match DEST-PER-DROPBOX -> now permitted
    client.put(
        "/api/approvals/APP-TEST-LIFE",
        json={
            "scope": {"employee_id": "EMP-008", "destination": "DEST-PER-DROPBOX", "classifications": ["Confidential"]},
            "valid_from": "2026-11-01T00:00:00Z",
            "valid_to": "2026-12-31T23:59:59Z",
            "approver": "EMP-016",
            "reason": "Approved exception",
            "status": "active",
            "evidence_refs": ["TICKET-778"],
        },
        headers=admin_h,
    )
    ok_item = client.get("/api/activities?search=ACT-APPR-CHECK", headers=admin_h).json()["items"][0]
    assert ok_item["decision_state"] == "permitted"
    assert "TICKET-778" in ok_item["evidence_ids"]

    # Revoke approval -> no longer permitted!
    client.put(
        "/api/approvals/APP-TEST-LIFE",
        json={
            "scope": {"employee_id": "EMP-008", "destination": "DEST-PER-DROPBOX", "classifications": ["Confidential"]},
            "valid_from": "2026-11-01T00:00:00Z",
            "valid_to": "2026-12-31T23:59:59Z",
            "approver": "EMP-016",
            "reason": "Revoked exception",
            "status": "revoked",
            "evidence_refs": ["TICKET-778"],
        },
        headers=admin_h,
    )
    revoked_item = client.get("/api/activities?search=ACT-APPR-CHECK", headers=admin_h).json()["items"][0]
    assert revoked_item["decision_state"] == "likely_violation"


def test_phase4_policy_department_and_asset_scopes(client, test_db):
    """Phase 4: Department and asset scopes enforced in backend evaluation, snapshotted in PolicyVersion, and explained."""
    admin_h = _login(client, "admin")

    # Fetch P-001
    policies = client.get("/api/policies", headers=admin_h).json()["policies"]
    p1 = next(p for p in policies if p["policy_id"] == "P-001")
    assert p1["department_scope"] == []
    assert p1["asset_scope"] == []

    # Narrow P-001 to DEPT-FIN and ASSET-003 only
    upd = client.put(
        "/api/policies/P-001?re_evaluate=true",
        json={
            "name": p1["name"],
            "description": p1["description"],
            "condition_json": p1["condition_json"],
            "severity": p1["severity"],
            "outcome": p1["outcome"],
            "enabled": True,
            "department_scope": ["DEPT-FIN"],
            "asset_scope": ["ASSET-003"],
            "endpoint_enforceable": True,
            "change_note": "Restrict P-001 to Finance billing asset test",
        },
        headers=admin_h,
    )
    assert upd.status_code == 200, upd.text
    latest_v = upd.json()["policy"]["versions"][0]
    assert latest_v["department_scope"] == ["DEPT-FIN"]
    assert latest_v["asset_scope"] == ["ASSET-003"]
    assert latest_v["endpoint_enforceable"] is True

    test_db.expire_all()
    # ACT-041 is EMP-003 (DEPT-FIN) + ASSET-003 -> matches combined scope -> P-001 likely_violation
    d_match = test_db.query(Decision).filter(Decision.activity_id == "ACT-041").first()
    assert d_match.state == "likely_violation"
    assert d_match.policy_id == "P-001"
    assert "DEPT-FIN" in d_match.matched_condition

    # ACT-042 is EMP-005 (DEPT-FIN) + ASSET-005 -> asset mismatch -> NOT P-001
    d_asset_miss = test_db.query(Decision).filter(Decision.activity_id == "ACT-042").first()
    assert d_asset_miss.policy_id != "P-001"
    six_q_miss = json.loads(d_asset_miss.six_questions)
    assert any("P-001 skipped" in s for s in six_q_miss["what_evidence_supports_it"]["scope_evaluation"])

    # ACT-044 is EMP-011 (DEPT-ENG) + ASSET-009 -> dept & asset mismatch -> NOT P-001
    d_dept_miss = test_db.query(Decision).filter(Decision.activity_id == "ACT-044").first()
    assert d_dept_miss.policy_id != "P-001"


def test_phase5_standalone_department_nodes_in_lineage_graph(client, test_db):
    """Phase 5: Graph contains unique standalone department nodes, employee->department edges, and recorded evidence links."""
    headers = _login(client, "analyst")
    graph = client.get("/api/graph", headers=headers).json()

    dept_nodes = [n for n in graph["nodes"] if n["type"] == "department"]
    assert len(dept_nodes) == 6
    dept_ids = [n["id"] for n in dept_nodes]
    assert len(dept_ids) == len(set(dept_ids))  # No duplicate department nodes
    assert "DEPT-FIN" in dept_ids and "DEPT-ENG" in dept_ids

    dept_mem_edges = [e for e in graph["edges"] if e["relation"] == "department_membership"]
    assert len(dept_mem_edges) > 0
    for e in dept_mem_edges:
        assert e["target"].startswith("DEPT-")
        assert e["source_record_id"]
        assert e["source_table"] in {"activities", "data_assets"}


def test_non_destructive_legacy_db_migration(tmp_path: Path):
    """Verify applying gap-closure schema migrations on a pre-existing DB preserves existing data cleanly."""
    db_path = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)

    # Create pre-gap minimal tables simulating an older DB without new columns
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE vendors (vendor_id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, contract_start VARCHAR NOT NULL, contract_end VARCHAR NOT NULL, dsa_flag BOOLEAN, approved_destinations TEXT, extension_record TEXT)"))
        conn.execute(text("CREATE TABLE approvals (approval_id VARCHAR PRIMARY KEY, scope TEXT NOT NULL, valid_from VARCHAR NOT NULL, valid_to VARCHAR NOT NULL, approver VARCHAR NOT NULL, reason TEXT NOT NULL)"))
        conn.execute(text("CREATE TABLE policies (policy_id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, description TEXT, version INTEGER NOT NULL, condition_json TEXT NOT NULL, severity VARCHAR, outcome VARCHAR NOT NULL, enabled BOOLEAN, updated_at DATETIME, updated_by VARCHAR)"))
        conn.execute(text("CREATE TABLE policy_versions (id INTEGER PRIMARY KEY AUTOINCREMENT, policy_id VARCHAR NOT NULL, version INTEGER NOT NULL, name VARCHAR NOT NULL, description TEXT, condition_json TEXT NOT NULL, severity VARCHAR NOT NULL, outcome VARCHAR NOT NULL, enabled BOOLEAN NOT NULL, changed_by VARCHAR NOT NULL, changed_at DATETIME, change_note TEXT)"))
        conn.execute(text("CREATE TABLE activities (activity_id VARCHAR PRIMARY KEY, raw_id VARCHAR, timestamp_raw VARCHAR NOT NULL, timestamp VARCHAR NOT NULL, actor_id VARCHAR, action VARCHAR, asset_id VARCHAR, source VARCHAR, destination VARCHAR, bytes INTEGER, approval_ref VARCHAR, business_purpose TEXT, raw_payload TEXT NOT NULL)"))

        conn.execute(text("INSERT INTO vendors VALUES ('VND-OLD', 'Legacy Vendor', '2026-01-01', '2026-12-31', 1, '[]', NULL)"))
        conn.execute(text("INSERT INTO policies VALUES ('P-001', 'Shadow AI', '', 1, '{\"actions\": [\"upload\", \"share\", \"transfer\", \"sync\"]}', 'critical', 'likely_violation', 1, NULL, 'system')"))
        conn.execute(text("INSERT INTO activities VALUES ('ACT-042', NULL, '2026-11-04T11:18:00Z', '2026-11-04T11:18:00Z', 'EMP-005', 'upload', 'ASSET-005', 'SharePoint', 'DEST-AI-SHADOW2', 1000, '', 'test', '{\"action\": \"upload\"}')"))

    apply_schema_migrations(engine)
    insp = inspect(engine)
    assert "description" in {c["name"] for c in insp.get_columns("vendors")}
    assert "status" in {c["name"] for c in insp.get_columns("approvals")}
    assert "department_scope" in {c["name"] for c in insp.get_columns("policy_versions")}

    SessionLocal = sessionmaker(bind=engine, future=True)
    db = SessionLocal()
    try:
        changed = ensure_gap_closure_updates(db)
        assert changed is True
        assert db.query(Vendor).filter(Vendor.vendor_id == "VND-OLD").first() is not None
        p1 = db.query(Policy).filter(Policy.policy_id == "P-001").first()
        assert "prompt" in json.loads(p1.condition_json)["actions"]
        act42 = db.query(Activity).filter(Activity.activity_id == "ACT-042").first()
        assert act42.action == "prompt"
    finally:
        db.close()
