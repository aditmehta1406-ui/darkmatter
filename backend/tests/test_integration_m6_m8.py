from tests.conftest import TEST_USERS


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_m6_m8_end_to_end_endpoint_to_explorer_graph_case_policy_and_reports(client, test_db):
    from app.models import DataAsset

    admin_h = {"Authorization": f"Bearer {_login(client, 'admin', TEST_USERS['admin'][2])}"}
    analyst_h = {"Authorization": f"Bearer {_login(client, 'analyst', TEST_USERS['analyst'][2])}"}

    # 1. Enroll an endpoint
    tok = client.post(
        "/api/endpoints/enrollment-tokens",
        json={"intended_device_name": "LAPTOP-CORP-42"},
        headers=admin_h,
    ).json()["enrollment_token"]

    enr = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": tok,
            "username": "analyst",
            "password": TEST_USERS["analyst"][2],
            "device_name": "LAPTOP-CORP-42",
            "hostname": "laptop-corp-42",
            "os_version": "Windows 11 Pro",
            "agent_version": "1.0.0",
        },
    ).json()
    ep_id = enr["endpoint_id"]
    ep_h = {"X-Endpoint-Id": ep_id, "X-Endpoint-Token": enr["endpoint_credential"]}

    # 2. Ingest a real endpoint telemetry event matching ASSET-003 -> DEST-AI-SHADOW1
    asset = test_db.query(DataAsset).filter(DataAsset.asset_id == "ASSET-003").first()
    ing = client.post(
        "/api/endpoints/telemetry",
        json={
            "events": [
                {
                    "event_id": "evt-m6-001",
                    "timestamp": "2026-12-20T14:30:00Z",
                    "event_category": "process_egress",
                    "action": "upload",
                    "file_name": asset.name,
                    "file_path": f"C:\\Users\\dbrooks\\Documents\\{asset.name}",
                    "file_hash": asset.sha256_hash,
                    "bytes": 1250000,
                    "process_name": "chrome.exe",
                    "destination_hint": "DEST-AI-SHADOW1",
                    "user_context": "EMP-003",
                    "collection_source": "DarkMatter.ProcessContextCollector",
                }
            ]
        },
        headers=ep_h,
    )
    assert ing.status_code == 200, ing.text
    act_id = ing.json()["results"][0]["activity_id"]

    # 3. Dashboard reflects live endpoint & telemetry separation
    dash = client.get("/api/dashboard/summary", headers=analyst_h).json()
    assert dash["endpoint_stats"]["active"] >= 1
    assert dash["real_telemetry_count"] == 1
    assert dash["seed_demo_count"] == 100
    assert dash["total_activities"] == 101

    # 4. Explorer separates endpoint_telemetry from seed_demo and filters by endpoint_id
    ep_acts = client.get(f"/api/activities?data_source=endpoint_telemetry&endpoint_id={ep_id}", headers=analyst_h).json()
    assert ep_acts["total"] == 1
    assert ep_acts["items"][0]["activity_id"] == act_id
    assert ep_acts["items"][0]["device_name"] == "LAPTOP-CORP-42"
    assert ep_acts["items"][0]["process_name"] == "chrome.exe"

    seed_acts = client.get("/api/activities?data_source=seed_demo", headers=analyst_h).json()
    assert seed_acts["total"] == 100

    # 5. Graph contains endpoint node and endpoint_activity edge
    graph = client.get("/api/graph?state=likely_violation", headers=analyst_h).json()
    assert any(n["id"] == ep_id and n["type"] == "endpoint" for n in graph["nodes"])
    assert any(e["source"] == ep_id and e["relation"] == "endpoint_activity" for e in graph["edges"])

    # 6. Case investigation workflow on the real endpoint event
    case_res = client.post("/api/cases", json={"activity_id": act_id, "priority": "high"}, headers=analyst_h)
    assert case_res.status_code == 200
    cid = case_res.json()["case_id"]
    assert client.post(f"/api/cases/{cid}/notes", json={"note_text": "Verified endpoint chrome.exe upload."}, headers=analyst_h).status_code == 200
    assert client.patch(f"/api/cases/{cid}", json={"status": "closed", "closure_reason": "User coached and access reviewed."}, headers=analyst_h).status_code == 200

    # 7. Policy update propagates to endpoint policy bundle
    pol_upd = client.put(
        "/api/policies/P-001?re_evaluate=false",
        json={
            "name": "Prohibit Restricted/Confidential Upload to Unapproved External AI",
            "description": "Updated scope",
            "condition_json": {"classifications": ["Restricted", "Confidential"], "actions": ["upload", "transfer", "share"], "destination_type": "AI", "destination_approved": False},
            "severity": "critical",
            "outcome": "likely_violation",
            "enabled": True,
            "change_note": "Add department scope",
            "department_scope": ["DEPT-FIN", "DEPT-ENG"],
            "endpoint_enforceable": True,
        },
        headers=admin_h,
    )
    assert pol_upd.status_code == 200
    assert pol_upd.json()["policy"]["endpoint_enforceable"] is True

    bundle = client.get("/api/endpoints/policy-bundle", headers=ep_h).json()
    p1 = next(p for p in bundle["policies"] if p["policy_id"] == "P-001")
    assert p1["endpoint_enforceable"] is True

    # 8. Endpoint Fleet Reports export cleanly in PDF, DOCX, HTML
    for fmt in ("pdf", "docx", "html"):
        rep = client.get(f"/api/reports/endpoints?format={fmt}", headers=analyst_h)
        assert rep.status_code == 200
        assert len(rep.content) > 200
