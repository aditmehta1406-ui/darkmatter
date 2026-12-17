from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import maybe_bootstrap_admin_from_env
from app.config import DEV_DEFAULT_JWT_SECRET, Settings
from app.database import Base, get_db
from app.main import app
from app.models import UserAccount
from tests.conftest import TEST_USERS


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_rbac_enforcement_and_audit_logs(client):
    """PT15: Verify 4 roles; read_only blocked from mutations; unauthenticated blocked; audit logs recorded."""
    assert client.get("/api/activities").status_code == 401

    ro_token = _login(client, "readonly", TEST_USERS["readonly"][2])
    ro_headers = {"Authorization": f"Bearer {ro_token}"}

    # Read works
    assert client.get("/api/activities", headers=ro_headers).status_code == 200
    # Mutations blocked
    assert client.post("/api/cases", json={"activity_id": "ACT-041"}, headers=ro_headers).status_code == 403
    assert client.post("/api/policies/re-evaluate", headers=ro_headers).status_code == 403

    admin_token = _login(client, "admin", TEST_USERS["admin"][2])
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    logs = client.get("/api/audit-logs", headers=admin_headers).json()["items"]
    assert any(l["what"] == "login" and l["who"] == "readonly" for l in logs)


def test_dashboard_matches_explorer_counts(client):
    """PT14: Executive dashboard numbers match Activity Explorer counts."""
    token = _login(client, "analyst", TEST_USERS["analyst"][2])
    headers = {"Authorization": f"Bearer {token}"}

    summary = client.get("/api/dashboard/summary", headers=headers).json()
    explorer_all = client.get("/api/activities", headers=headers).json()
    assert summary["total_activities"] == explorer_all["total"] == 100

    for state, count in summary["by_state"].items():
        filtered = client.get(f"/api/activities?state={state}", headers=headers).json()
        assert filtered["total"] == count


def test_case_workflow_override_and_exports(client):
    """PT12 & PT16: Create case, add note, enforce closure_reason, reviewer override preserves decision, export reports."""
    analyst_token = _login(client, "analyst", TEST_USERS["analyst"][2])
    analyst_h = {"Authorization": f"Bearer {analyst_token}"}

    # Create case
    case = client.post("/api/cases", json={"activity_id": "ACT-041", "priority": "high"}, headers=analyst_h).json()
    cid = case["case_id"]
    assert case["decision_state"] == "likely_violation"

    # Add note
    note_res = client.post(f"/api/cases/{cid}/notes", json={"note_text": "Contacted user and verified prompt content."}, headers=analyst_h)
    assert note_res.status_code == 200
    assert len(note_res.json()["notes"]) == 1

    # Attempt close without closure_reason -> 400
    bad_close = client.patch(f"/api/cases/{cid}", json={"status": "closed"}, headers=analyst_h)
    assert bad_close.status_code == 400

    # Reviewer override preserves original decision_state
    rev_token = _login(client, "reviewer", TEST_USERS["reviewer"][2])
    rev_h = {"Authorization": f"Bearer {rev_token}"}
    ov_res = client.post(
        f"/api/cases/{cid}/override",
        json={"override_state": "needs_review", "reason": "Pending retroactive CISO sign-off"},
        headers=rev_h,
    )
    assert ov_res.status_code == 200
    assert ov_res.json()["decision_state"] == "likely_violation"
    assert ov_res.json()["reviewer_override_state"] == "needs_review"

    # Close with mandatory closure_reason
    close_res = client.patch(
        f"/api/cases/{cid}",
        json={"status": "closed", "closure_reason": "Access revoked and user trained."},
        headers=rev_h,
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"

    # Export Executive & Case reports in PDF, DOCX, HTML
    for fmt in ("pdf", "docx", "html"):
        r1 = client.get(f"/api/reports/executive?format={fmt}", headers=rev_h)
        assert r1.status_code == 200 and len(r1.content) > 200
        r2 = client.get(f"/api/reports/case/{cid}?format={fmt}", headers=rev_h)
        assert r2.status_code == 200 and len(r2.content) > 200


def test_safe_upload_validation_and_malformed_handling(client):
    """Verify safe parsing rejects binaries and handles malformed/duplicate rows gracefully."""
    admin_token = _login(client, "admin", TEST_USERS["admin"][2])
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Reject binary MZ header disguised as .csv
    bad = client.post(
        "/api/activities/import",
        files={"file": ("evil.csv", b"MZ\x90\x00binary", "text/csv")},
        headers=headers,
    )
    assert bad.status_code == 400

    # Handle valid + malformed + duplicate row gracefully
    csv_payload = (
        "activity_id,timestamp,actor_id,action,asset_id,source,destination,bytes,approval_ref,business_purpose\n"
        "ACT-001,2026-11-05T10:00:00Z,EMP-001,share,ASSET-004,SharePoint,DEST-VND-001,1000,APP-001,dup\n"
        "ACT-901,not-a-timestamp,EMP-001,share,ASSET-004,SharePoint,DEST-VND-001,1000,,bad ts\n"
        "ACT-902,2026-11-20T12:00:00Z,EMP-003,upload,ASSET-003,Vault,DEST-AI-SHADOW1,5000,,=CMD|calc\n"
    ).encode("utf-8")

    ok = client.post(
        "/api/activities/import",
        files={"file": ("batch.csv", csv_payload, "text/csv")},
        headers=headers,
    )
    assert ok.status_code == 200
    summary = ok.json()["import_summary"]
    assert summary["duplicates_skipped"] == 1
    assert summary["malformed"] == 1
    assert summary["imported"] == 1


def test_initial_admin_bootstrap_and_user_management(empty_client, test_db):
    """Verify one-time admin bootstrap, refusal of duplicate bootstrap, password hashing, and admin user creation."""
    # Initially zero admins exist
    status_res = empty_client.get("/api/auth/bootstrap-status")
    assert status_res.status_code == 200
    assert status_res.json()["admin_exists"] is False

    # Create initial admin
    first_pw = "OwnerBootstrap!9876"
    boot_res = empty_client.post(
        "/api/auth/bootstrap-admin",
        json={"username": "adit_admin", "display_name": "Adit Admin", "password": first_pw},
    )
    assert boot_res.status_code == 201
    token = boot_res.json()["access_token"]
    assert "password" not in boot_res.json()

    # Subsequent bootstrap attempts are refused
    assert empty_client.get("/api/auth/bootstrap-status").json()["admin_exists"] is True
    dup_res = empty_client.post(
        "/api/auth/bootstrap-admin",
        json={"username": "second_admin", "display_name": "Rogue", "password": "AnotherStrong!Password"},
    )
    assert dup_res.status_code == 409

    # Admin can create additional users; password hash stored securely and never returned
    admin_headers = {"Authorization": f"Bearer {token}"}
    create_res = empty_client.post(
        "/api/auth/users",
        headers=admin_headers,
        json={
            "username": "new_analyst",
            "display_name": "New Analyst",
            "role": "analyst",
            "password": "AnalystUser!2026",
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["username"] == "new_analyst"
    assert "password" not in create_res.json()
    assert "password_hash" not in create_res.json()

    # Non-admin cannot create users
    analyst_token = _login(empty_client, "new_analyst", "AnalystUser!2026")
    forbid_res = empty_client.post(
        "/api/auth/users",
        headers={"Authorization": f"Bearer {analyst_token}"},
        json={
            "username": "escalated",
            "display_name": "Escalated",
            "role": "admin",
            "password": "Escalated!2026",
        },
    )
    assert forbid_res.status_code == 403

    # Verify stored password is PBKDF2-hashed in DB (not plaintext)
    admin_row = test_db.query(UserAccount).filter(UserAccount.username == "admin").first()
    assert admin_row is not None
    assert admin_row.password_hash.startswith("pbkdf2_sha256$")
    assert TEST_USERS["admin"][2] not in admin_row.password_hash


def test_production_rejects_dev_secrets_debug_and_wildcard_cors():
    """Verify production configuration rejects default JWT secret, debug mode, and wildcard CORS."""
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret=DEV_DEFAULT_JWT_SECRET)

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret="9f8c7e6d5b4a3210fedcba9876543210abcdef0123456789",
            debug=True,
        )

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret="9f8c7e6d5b4a3210fedcba9876543210abcdef0123456789",
            cors_origins="*",
        )


def test_concurrent_bootstrap_creates_single_admin_and_blocks_env_bootstrap(tmp_path: Path, monkeypatch):
    """Verify simultaneous bootstrap requests create exactly one admin and disable env bootstrap."""
    db_path = tmp_path / "concurrent_darkmatter.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    Base.metadata.create_all(bind=eng)

    def override_db():
        s = LocalSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    barrier = threading.Barrier(6)

    def attempt(idx: int) -> int:
        with TestClient(app) as c:
            barrier.wait(timeout=5)
            res = c.post(
                "/api/auth/bootstrap-admin",
                json={
                    "username": f"admin_{idx}",
                    "display_name": f"Admin {idx}",
                    "password": f"StrongAdmin!{idx}0000",
                },
            )
            return res.status_code

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(attempt, range(6)))

        assert sorted(statuses) == [201, 409, 409, 409, 409, 409]

        verify_db = LocalSession()
        try:
            admins = verify_db.query(UserAccount).filter(UserAccount.role == "admin").all()
            assert len(admins) == 1
            winner = admins[0]
            assert winner.password_hash.startswith("pbkdf2_sha256$")

            # Existing admin must prevent env-var bootstrap
            monkeypatch.setattr("app.auth.settings.initial_admin_username", "env_override_admin")
            monkeypatch.setattr("app.auth.settings.initial_admin_password", "EnvOverride!2026")
            assert maybe_bootstrap_admin_from_env(verify_db) is False
            assert verify_db.query(UserAccount).filter(UserAccount.role == "admin").count() == 1
        finally:
            verify_db.close()
    finally:
        app.dependency_overrides.clear()
        eng.dispose()
