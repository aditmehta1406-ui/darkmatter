import json
from tests.conftest import TEST_USERS


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_m2_enrollment_token_rbac_and_single_use(client):
    analyst_h = {"Authorization": f"Bearer {_login(client, 'analyst', TEST_USERS['analyst'][2])}"}
    admin_h = {"Authorization": f"Bearer {_login(client, 'admin', TEST_USERS['admin'][2])}"}

    # Non-admin cannot issue enrollment token
    assert (
        client.post(
            "/api/endpoints/enrollment-tokens",
            json={"intended_device_name": "LAPTOP-01"},
            headers=analyst_h,
        ).status_code
        == 403
    )

    # Admin creates enrollment token
    tok_res = client.post(
        "/api/endpoints/enrollment-tokens",
        json={"intended_device_name": "LAPTOP-FIN-01", "expires_hours": 12},
        headers=admin_h,
    )
    assert tok_res.status_code == 201, tok_res.text
    raw_token = tok_res.json()["enrollment_token"]
    assert raw_token.startswith("dkm_enr_")

    # Wrong user password fails enrollment
    bad_pw = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": raw_token,
            "username": "analyst",
            "password": "WrongPassword!",
            "device_name": "LAPTOP-FIN-01",
            "hostname": "laptop-fin-01",
            "os_version": "Windows 11 Pro 24H2",
            "agent_version": "1.0.0",
        },
    )
    assert bad_pw.status_code == 401

    # Valid enrollment succeeds
    ok = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": raw_token,
            "username": "analyst",
            "password": TEST_USERS["analyst"][2],
            "device_name": "LAPTOP-FIN-01",
            "hostname": "laptop-fin-01",
            "os_version": "Windows 11 Pro 24H2",
            "agent_version": "1.0.0",
        },
    )
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["endpoint_id"].startswith("EP-")
    assert body["endpoint_credential"].startswith("dkm_ep_")
    assert body["status"] == "active"
    assert len(body["policy_bundle"]["policies"]) >= 10

    # Reusing the same single-use token is rejected
    reuse = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": raw_token,
            "username": "analyst",
            "password": TEST_USERS["analyst"][2],
            "device_name": "LAPTOP-FIN-02",
            "hostname": "laptop-fin-02",
            "os_version": "Windows 11 Pro",
            "agent_version": "1.0.0",
        },
    )
    assert reuse.status_code == 409


def test_m2_heartbeat_telemetry_dedup_correlation_and_revocation(client, test_db):
    from app.models import Activity, DataAsset, Decision, TelemetryIngestRecord

    admin_h = {"Authorization": f"Bearer {_login(client, 'admin', TEST_USERS['admin'][2])}"}
    tok = client.post("/api/endpoints/enrollment-tokens", json={"intended_device_name": "WS-ENG-09"}, headers=admin_h).json()["enrollment_token"]

    enr = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": tok,
            "username": "reviewer",
            "password": TEST_USERS["reviewer"][2],
            "device_name": "WS-ENG-09",
            "hostname": "ws-eng-09",
            "os_version": "Windows 11 Enterprise",
            "agent_version": "1.0.0",
        },
    ).json()
    ep_id = enr["endpoint_id"]
    ep_headers = {"X-Endpoint-Id": ep_id, "X-Endpoint-Token": enr["endpoint_credential"]}

    # Unauthenticated heartbeat rejected
    assert client.post("/api/endpoints/heartbeat", json={"monitoring_status": "healthy", "sync_status": "synced"}).status_code == 401

    # Valid heartbeat succeeds
    hb = client.post(
        "/api/endpoints/heartbeat",
        json={
            "monitoring_status": "healthy",
            "sync_status": "synced",
            "queue_depth": 0,
            "agent_version": "1.0.0",
            "collector_states": {"file": "running", "usb": "running", "process": "running"},
        },
        headers=ep_headers,
    )
    assert hb.status_code == 200
    assert hb.json()["monitoring_enabled"] is True

    # Fetch an existing Restricted asset with resolved owner for real correlation
    restricted_asset = test_db.query(DataAsset).filter(DataAsset.classification == "Restricted", DataAsset.owner_id.isnot(None)).first()
    assert restricted_asset is not None

    # Submit telemetry batch: 1 correlated violation, 1 duplicate of same ID, 1 malformed timestamp
    ev_batch = {
        "batch_id": "BATCH-TEST-01",
        "events": [
            {
                "event_id": "evt-0001",
                "timestamp": "2026-12-20T10:00:00Z",
                "event_category": "process_egress",
                "action": "upload",
                "file_name": restricted_asset.name,
                "file_path": f"C:\\Users\\reviewer\\Documents\\{restricted_asset.name}",
                "file_hash": restricted_asset.sha256_hash,
                "bytes": 2400000,
                "process_name": "msedge.exe",
                "destination_hint": "DEST-AI-SHADOW1",
                "user_context": "EMP-003",
                "collection_source": "DarkMatter.ProcessContextCollector",
            },
            {
                "event_id": "evt-0001",
                "timestamp": "2026-12-20T10:00:00Z",
                "event_category": "process_egress",
                "action": "upload",
                "file_name": restricted_asset.name,
                "file_hash": restricted_asset.sha256_hash,
                "bytes": 2400000,
                "destination_hint": "DEST-AI-SHADOW1",
                "collection_source": "DarkMatter.ProcessContextCollector",
            },
            {
                "event_id": "evt-bad-ts",
                "timestamp": "not-a-timestamp",
                "event_category": "file_activity",
                "action": "create",
                "collection_source": "DarkMatter.FileActivityCollector",
            },
        ],
    }
    ing = client.post("/api/endpoints/telemetry", json=ev_batch, headers=ep_headers)
    assert ing.status_code == 200, ing.text
    ing_body = ing.json()
    assert ing_body["accepted"] == 1
    assert ing_body["duplicates_skipped"] == 1
    assert ing_body["rejected"] == 1
    assert ing_body["results"][0]["decision_state"] == "likely_violation"

    # Verify DB Activity tagged as endpoint_telemetry and Decision linked
    act_id = ing_body["results"][0]["activity_id"]
    act = test_db.query(Activity).filter(Activity.activity_id == act_id).first()
    assert act is not None
    assert act.data_source == "endpoint_telemetry"
    assert act.endpoint_id == ep_id
    dec = test_db.query(Decision).filter(Decision.activity_id == act_id).first()
    assert dec.state == "likely_violation"
    assert dec.policy_id == "P-001"

    # Disable then re-enable endpoint
    assert client.post(f"/api/endpoints/{ep_id}/disable", json={"reason": "Maintenance"}, headers=admin_h).status_code == 200
    assert (
        client.post(
            "/api/endpoints/telemetry",
            json={
                "events": [
                    {
                        "event_id": "evt-while-disabled",
                        "timestamp": "2026-12-20T10:05:00Z",
                        "event_category": "file_activity",
                        "action": "create",
                        "collection_source": "DarkMatter.FileActivityCollector",
                    }
                ]
            },
            headers=ep_headers,
        ).status_code
        == 403
    )
    assert client.post(f"/api/endpoints/{ep_id}/enable", json={"reason": "Done"}, headers=admin_h).status_code == 200

    # Revoke endpoint -> heartbeat & telemetry permanently blocked (403)
    rev = client.post(f"/api/endpoints/{ep_id}/revoke", json={"reason": "Lost device"}, headers=admin_h)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"
    assert client.post(f"/api/endpoints/{ep_id}/enable", json={"reason": "Try re-enable"}, headers=admin_h).status_code == 409
    assert client.post("/api/endpoints/heartbeat", json={"monitoring_status": "healthy", "sync_status": "synced"}, headers=ep_headers).status_code == 403
    assert (
        client.post(
            "/api/endpoints/telemetry",
            json={
                "events": [
                    {
                        "event_id": "evt-after-revoke",
                        "timestamp": "2026-12-20T10:10:00Z",
                        "event_category": "file_activity",
                        "action": "create",
                        "collection_source": "DarkMatter.FileActivityCollector",
                    }
                ]
            },
            headers=ep_headers,
        ).status_code
        == 403
    )
    revoked_log = (
        test_db.query(TelemetryIngestRecord)
        .filter(TelemetryIngestRecord.endpoint_id == ep_id, TelemetryIngestRecord.event_id == "evt-after-revoke")
        .first()
    )
    assert revoked_log is not None
    assert revoked_log.validation_status == "rejected_revoked"
