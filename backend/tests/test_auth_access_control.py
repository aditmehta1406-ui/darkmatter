from datetime import datetime, timedelta, timezone
import jwt

from app.config import settings
from app.models import AuditLog, DataAsset, UserAccount
from tests.conftest import TEST_USERS


def _login(client, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_login_logout_me_and_token_expiration(client, test_db):
    """Verify valid/invalid login, username trim, /me verification, expired JWT rejection, and auditable logout."""
    # Valid login (including whitespace trimming)
    ok = _login(client, " admin ", TEST_USERS["admin"][2])
    assert ok.status_code == 200, ok.text
    token = ok.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Invalid password & unknown user return uniform 401
    bad_pw = _login(client, "admin", "WrongPassword!999")
    bad_user = _login(client, "nonexistent_user", "SomePassword!123")
    assert bad_pw.status_code == 401
    assert bad_user.status_code == 401
    assert bad_pw.json()["detail"] == bad_user.json()["detail"]

    # Session persists / validates cleanly via /api/auth/me
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "admin"
    assert me.json()["role"] == "admin"

    # Expired token is rejected across protected APIs
    expired_payload = {
        "sub": "admin",
        "role": "admin",
        "display_name": "Test Admin",
        "iat": int((datetime.now(timezone.utc) - timedelta(hours=10)).timestamp()),
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
    }
    expired_tok = jwt.encode(expired_payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401
    assert client.get("/api/dashboard/summary", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

    # Logout records audit event
    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert out.json()["status"] == "logged_out"

    logs = test_db.query(AuditLog).filter(AuditLog.who == "admin", AuditLog.what == "logout").all()
    assert len(logs) >= 1


def test_rbac_permission_matrix_and_user_enumeration_lockdown(client):
    """Verify RBAC boundaries across all 4 roles match UI and backend authorization rules."""
    # Unauthenticated blocked everywhere
    for path in ("/api/auth/me", "/api/auth/users", "/api/dashboard/summary", "/api/activities", "/api/policies", "/api/cases"):
        assert client.get(path).status_code == 401

    tokens = {}
    for uname in ("admin", "reviewer", "analyst", "readonly"):
        res = _login(client, uname, TEST_USERS[uname][2])
        assert res.status_code == 200
        tokens[uname] = {"Authorization": f"Bearer {res.json()['access_token']}"}

    # User list strictly admin-only
    assert client.get("/api/auth/users", headers=tokens["admin"]).status_code == 200
    for other in ("reviewer", "analyst", "readonly"):
        assert client.get("/api/auth/users", headers=tokens[other]).status_code == 403

    # Read-only can read dashboards/reports/activities but cannot mutate anything
    assert client.get("/api/dashboard/summary", headers=tokens["readonly"]).status_code == 200
    assert client.get("/api/reports/executive?format=html", headers=tokens["readonly"]).status_code == 200
    assert client.post("/api/cases", json={"activity_id": "ACT-041"}, headers=tokens["readonly"]).status_code == 403
    assert client.post("/api/policies/re-evaluate", headers=tokens["readonly"]).status_code == 403

    # Analyst can open cases and re-evaluate, but cannot override, edit policies, edit vendors, edit roles, or manage users
    assert client.post("/api/policies/re-evaluate", headers=tokens["analyst"]).status_code == 200
    c_res = client.post("/api/cases", json={"activity_id": "ACT-042", "priority": "high"}, headers=tokens["analyst"])
    assert c_res.status_code == 200
    cid = c_res.json()["case_id"]
    assert client.post(
        f"/api/cases/{cid}/override",
        json={"override_state": "permitted", "reason": "Analyst forbidden"},
        headers=tokens["analyst"],
    ).status_code == 403
    assert client.post(
        "/api/roles",
        json={"name": "AnalystAttempt", "baseline_download_mb": 10, "allowed_classifications": ["Public"]},
        headers=tokens["analyst"],
    ).status_code == 403
    assert client.post(
        "/api/vendors",
        json={"name": "AnalystVendor", "contract_start": "2026-01-01", "contract_end": "2026-12-31"},
        headers=tokens["analyst"],
    ).status_code == 403

    # Reviewer can override cases and manage approvals/vendors, but cannot manage users, roles, or retention
    assert client.put("/api/activities/retention", json={"retention_days": 90, "purge_expired": False}, headers=tokens["reviewer"]).status_code == 403
    assert client.post(
        "/api/endpoints/enrollment-tokens",
        json={"intended_device_name": "DEV-01"},
        headers=tokens["reviewer"],
    ).status_code == 403


def test_admin_user_lifecycle_password_reset_and_disabled_account(client, test_db):
    """Verify user creation, role assignment, password reset, audit sanitization, and disabled account lockout."""
    admin_h = {"Authorization": f"Bearer {_login(client, 'admin', TEST_USERS['admin'][2]).json()['access_token']}"}
    analyst_h = {"Authorization": f"Bearer {_login(client, 'analyst', TEST_USERS['analyst'][2]).json()['access_token']}"}

    # Self-deactivation and removing sole admin role blocked
    assert client.patch("/api/auth/users/admin", json={"active": False}, headers=admin_h).status_code == 400
    assert client.patch("/api/auth/users/admin", json={"role": "analyst"}, headers=admin_h).status_code == 400

    # Admin creates new user
    initial_pw = "InitialDemoPass!2026"
    created = client.post(
        "/api/auth/users",
        json={
            "username": "rbac_demo",
            "display_name": "RBAC Demo User",
            "role": "read_only",
            "password": initial_pw,
        },
        headers=admin_h,
    )
    assert created.status_code == 201
    assert "password" not in created.json()

    # Non-admin cannot reset passwords
    assert client.post(
        "/api/auth/users/rbac_demo/reset-password",
        json={"new_password": "HijackAttempt!2026"},
        headers=analyst_h,
    ).status_code == 403

    # Weak password rejected
    assert client.post(
        "/api/auth/users/rbac_demo/reset-password",
        json={"new_password": "short"},
        headers=admin_h,
    ).status_code == 422

    # Admin changes role to reviewer and resets password
    role_upd = client.patch("/api/auth/users/rbac_demo", json={"role": "reviewer"}, headers=admin_h)
    assert role_upd.status_code == 200
    assert role_upd.json()["role"] == "reviewer"

    new_pw = "RotatedSecurePass!2026"
    rst = client.post(
        "/api/auth/users/rbac_demo/reset-password",
        json={"new_password": new_pw},
        headers=admin_h,
    )
    assert rst.status_code == 200

    # Old password fails; new password succeeds with updated role
    assert _login(client, "rbac_demo", initial_pw).status_code == 401
    demo_login = _login(client, "rbac_demo", new_pw)
    assert demo_login.status_code == 200
    assert demo_login.json()["role"] == "reviewer"
    demo_tok = demo_login.json()["access_token"]
    demo_h = {"Authorization": f"Bearer {demo_tok}"}
    assert client.get("/api/auth/me", headers=demo_h).status_code == 200

    # Audit log records reset_password without leaking plaintext or hashes
    audit_res = client.get("/api/audit-logs?limit=200", headers=admin_h).json()["items"]
    reset_logs = [l for l in audit_res if l["what"] == "reset_password" and l["object_id"] == "rbac_demo"]
    assert len(reset_logs) == 1
    assert new_pw not in str(reset_logs[0])
    assert initial_pw not in str(reset_logs[0])

    # Disabling account blocks both new login AND existing valid token immediately
    dis = client.patch("/api/auth/users/rbac_demo", json={"active": False}, headers=admin_h)
    assert dis.status_code == 200
    assert dis.json()["active"] is False
    assert client.get("/api/auth/me", headers=demo_h).status_code == 401
    assert _login(client, "rbac_demo", new_pw).status_code == 401


def test_endpoint_authentication_independent_of_user_session(client, test_db):
    """Verify Windows endpoint agent authenticates separately from UI login, user password resets, or UI logout."""
    admin_h = {"Authorization": f"Bearer {_login(client, 'admin', TEST_USERS['admin'][2]).json()['access_token']}"}
    tok = client.post("/api/endpoints/enrollment-tokens", json={"intended_device_name": "WS-INDEP-01"}, headers=admin_h).json()["enrollment_token"]

    # Enroll using analyst credentials once
    analyst_pw = TEST_USERS["analyst"][2]
    enr = client.post(
        "/api/endpoints/enroll",
        json={
            "enrollment_token": tok,
            "username": "analyst",
            "password": analyst_pw,
            "device_name": "WS-INDEP-01",
            "hostname": "ws-indep-01",
            "os_version": "Windows 11 Pro",
            "agent_version": "1.0.0",
        },
    )
    assert enr.status_code == 201
    ep_id = enr.json()["endpoint_id"]
    ep_cred = enr.json()["endpoint_credential"]
    ep_headers = {"X-Endpoint-Id": ep_id, "X-Endpoint-Token": ep_cred}

    # Cross-auth separation: web JWT fails on endpoint auth; endpoint cred fails on web auth
    assert client.post("/api/endpoints/heartbeat", json={"monitoring_status": "healthy", "sync_status": "synced"}, headers=admin_h).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {ep_cred}"}).status_code == 401

    # Reset enrolled user's web password -> endpoint device credential still works independently!
    assert client.post(
        "/api/auth/users/analyst/reset-password",
        json={"new_password": "AnalystNewPassword!999"},
        headers=admin_h,
    ).status_code == 200

    hb = client.post(
        "/api/endpoints/heartbeat",
        json={"monitoring_status": "healthy", "sync_status": "synced", "queue_depth": 0, "agent_version": "1.0.0"},
        headers=ep_headers,
    )
    assert hb.status_code == 200

    asset = test_db.query(DataAsset).filter(DataAsset.classification == "Restricted", DataAsset.owner_id.isnot(None)).first()
    tel = client.post(
        "/api/endpoints/telemetry",
        json={
            "batch_id": "B-INDEP-1",
            "events": [
                {
                    "event_id": "evt-indep-1",
                    "timestamp": "2026-12-21T02:00:00Z",
                    "event_category": "process_egress",
                    "action": "prompt",
                    "file_name": asset.name,
                    "file_hash": asset.sha256_hash,
                    "bytes": 1024,
                    "process_name": "chrome.exe",
                    "destination_hint": "DEST-AI-SHADOW1",
                    "collection_source": "DarkMatter.ProcessContextCollector",
                }
            ],
        },
        headers=ep_headers,
    )
    assert tel.status_code == 200
    assert tel.json()["accepted"] == 1

    # Disabled or revoked device is blocked immediately (403)
    assert client.post(f"/api/endpoints/{ep_id}/disable", json={"reason": "Security hold"}, headers=admin_h).status_code == 200
    assert client.post(
        "/api/endpoints/telemetry",
        json={
            "events": [
                {
                    "event_id": "evt-indep-2",
                    "timestamp": "2026-12-21T02:01:00Z",
                    "event_category": "file_activity",
                    "action": "copy",
                    "collection_source": "DarkMatter.FileActivityCollector",
                }
            ]
        },
        headers=ep_headers,
    ).status_code == 403


def test_cli_reset_admin_password_preserves_db_and_verifies_hash(client, test_db):
    """Verify CLI hidden-prompt admin password reset updates only admin hash, preserves DB records, and leaks nothing."""
    from app.auth import verify_password
    from app.models import Activity
    from app.reset_admin_password import reset_existing_admin_password

    other_hashes_before = {
        u.username: u.password_hash
        for u in test_db.query(UserAccount).filter(UserAccount.username != "admin").all()
    }
    admin_hash_before = test_db.query(UserAccount).filter(UserAccount.username == "admin").first().password_hash

    # Mismatch rejected without changing DB
    answers = iter(["ValidLongPass!1", "DifferentLongPass!2"])
    ok_mismatch, msg_mismatch = reset_existing_admin_password(test_db, prompt_fn=lambda _: next(answers))
    assert ok_mismatch is False
    assert "do not match" in msg_mismatch
    assert test_db.query(UserAccount).filter(UserAccount.username == "admin").first().password_hash == admin_hash_before

    # Short password rejected without changing DB
    short_answers = iter(["short", "short"])
    ok_short, _ = reset_existing_admin_password(test_db, prompt_fn=lambda _: next(short_answers))
    assert ok_short is False
    assert test_db.query(UserAccount).filter(UserAccount.username == "admin").first().password_hash == admin_hash_before

    # Valid hidden prompt updates only admin, verifies hash, preserves all records, and prints zero secrets
    new_admin_pw = "FreshCliAdmin!2026Strong"
    valid_answers = iter([new_admin_pw, new_admin_pw])
    ok_reset, msg_ok = reset_existing_admin_password(test_db, prompt_fn=lambda _: next(valid_answers))
    assert ok_reset is True
    assert new_admin_pw not in msg_ok
    assert "pbkdf2_sha256" not in msg_ok

    test_db.expire_all()
    admin_after = test_db.query(UserAccount).filter(UserAccount.username == "admin").first()
    assert admin_after is not None
    assert admin_after.password_hash != admin_hash_before
    assert verify_password(new_admin_pw, admin_after.password_hash) is True

    # Other users untouched & activity count preserved
    other_hashes_after = {
        u.username: u.password_hash
        for u in test_db.query(UserAccount).filter(UserAccount.username != "admin").all()
    }
    assert other_hashes_after == other_hashes_before
    assert test_db.query(UserAccount).count() == 4
    assert test_db.query(Activity).count() == 100

    # Login immediately succeeds with new password and fails with old
    assert _login(client, "admin", TEST_USERS["admin"][2]).status_code == 401
    assert _login(client, "admin", new_admin_pw).status_code == 200
