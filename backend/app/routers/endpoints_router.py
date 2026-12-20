from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.auth import get_current_user, hash_password, require_roles, verify_password
from app.config import settings
from app.database import get_db
from app.decision_engine import evaluate_activity
from app.graph_builder import rebuild_lineage_edges
from app.models import (
    Activity,
    Approval,
    AssetLocation,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Endpoint,
    EndpointHeartbeat,
    EnrollmentToken,
    Organization,
    Policy,
    Role,
    TelemetryIngestRecord,
    UserAccount,
    Vendor,
    VendorAccess,
)
from app.schemas import (
    EndpointActionRequest,
    EndpointEnrollRequest,
    EndpointHeartbeatRequest,
    EnrollmentTokenCreateRequest,
    TelemetryBatchRequest,
)
from app.seed_loader import log_audit, normalize_timestamp, sanitize_text_field

router = APIRouter(prefix="/api/endpoints", tags=["Endpoint Enrollment & Telemetry"])


def _hash_enrollment_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_effective_endpoint_status(ep: Endpoint) -> str:
    if ep.status in ("revoked", "disabled", "pending_enrollment"):
        return ep.status
    last_seen = _as_utc(ep.last_seen_at)
    if last_seen is None:
        return ep.status
    age = (datetime.now(timezone.utc) - last_seen).total_seconds()
    if age > settings.endpoint_offline_seconds:
        return "offline"
    return ep.status


def _build_policy_bundle(db: Session) -> dict:
    policies = db.query(Policy).filter(Policy.enabled.is_(True)).order_by(Policy.policy_id.asc()).all()
    destinations = db.query(Destination).all()
    return {
        "bundle_version": sum(p.version for p in policies),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "default_monitored_folders": ["Documents", "Desktop", "Downloads"],
        "policies": [
            {
                "policy_id": p.policy_id,
                "name": p.name,
                "version": p.version,
                "severity": p.severity,
                "outcome": p.outcome,
                "condition_json": json.loads(p.condition_json or "{}"),
                "endpoint_enforceable": bool(p.endpoint_enforceable),
            }
            for p in policies
        ],
        "monitored_destinations": [
            {
                "dest_id": d.dest_id,
                "name": d.name,
                "type": d.type,
                "category": d.category,
                "approved": bool(d.approved),
            }
            for d in destinations
        ],
    }


def _serialize_endpoint(ep: Endpoint, org_name: str = "DARKMATTER Enterprise") -> dict:
    effective_status = compute_effective_endpoint_status(ep)
    return {
        "endpoint_id": ep.endpoint_id,
        "org_id": ep.org_id,
        "org_name": org_name,
        "device_name": ep.device_name,
        "hostname": ep.hostname,
        "os_version": ep.os_version,
        "agent_version": ep.agent_version,
        "enrolled_user": ep.enrolled_user,
        "enrolled_employee_id": ep.enrolled_employee_id,
        "status": effective_status,
        "stored_status": ep.status,
        "monitoring_status": "offline" if effective_status == "offline" else ep.monitoring_status,
        "sync_status": "offline" if effective_status == "offline" else ep.sync_status,
        "credential_prefix": ep.credential_prefix,
        "last_seen_at": _as_utc(ep.last_seen_at).isoformat() if ep.last_seen_at else None,
        "last_sync_at": _as_utc(ep.last_sync_at).isoformat() if ep.last_sync_at else None,
        "enrolled_at": _as_utc(ep.enrolled_at).isoformat() if ep.enrolled_at else None,
        "revoked_at": _as_utc(ep.revoked_at).isoformat() if ep.revoked_at else None,
        "revoked_by": ep.revoked_by,
        "revoke_reason": ep.revoke_reason,
        "ip_address": ep.ip_address,
        "metadata": json.loads(ep.metadata_json or "{}"),
    }


def get_authenticated_endpoint(
    x_endpoint_id: str | None = Header(default=None, alias="X-Endpoint-Id"),
    x_endpoint_token: str | None = Header(default=None, alias="X-Endpoint-Token"),
    db: Session = Depends(get_db),
) -> Endpoint:
    if not x_endpoint_id or not x_endpoint_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Endpoint authentication headers (X-Endpoint-Id, X-Endpoint-Token) are required.",
        )
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == x_endpoint_id.strip()).first()
    if not ep or not verify_password(x_endpoint_token.strip(), ep.credential_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid endpoint identity or credential.",
        )
    return ep


# =============================================================================
# 1. Enrollment Token Management (Administrator)
# =============================================================================

@router.post("/enrollment-tokens", status_code=status.HTTP_201_CREATED)
def create_enrollment_token(
    req: EnrollmentTokenCreateRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.org_id == req.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail=f"Organization '{req.org_id}' not found.")

    raw_token = f"dkm_enr_{secrets.token_urlsafe(24)}"
    token_id = f"ETOK-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=req.expires_hours)

    rec = EnrollmentToken(
        token_id=token_id,
        org_id=org.org_id,
        token_hash=_hash_enrollment_token(raw_token),
        token_prefix=raw_token[:14],
        intended_device_name=(req.intended_device_name or "").strip() or None,
        created_by=admin.username,
        created_at=now,
        expires_at=expires_at,
        revoked=False,
    )
    db.add(rec)
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="enrollment_token_create",
        object_type="enrollment_token",
        object_id=token_id,
        after_obj={"org_id": org.org_id, "intended_device_name": rec.intended_device_name, "expires_at": expires_at.isoformat()},
    )
    db.commit()
    return {
        "token_id": token_id,
        "org_id": org.org_id,
        "org_name": org.name,
        "enrollment_token": raw_token,
        "token_prefix": rec.token_prefix,
        "intended_device_name": rec.intended_device_name,
        "expires_at": expires_at.isoformat(),
    }


@router.get("/enrollment-tokens")
def list_enrollment_tokens(
    admin: UserAccount = Depends(require_roles(["admin", "reviewer", "analyst"])),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    tokens = db.query(EnrollmentToken).order_by(EnrollmentToken.created_at.desc()).limit(50).all()
    out = []
    for t in tokens:
        exp = _as_utc(t.expires_at)
        if t.revoked:
            st = "revoked"
        elif t.used_at is not None:
            st = "used"
        elif exp and exp < now:
            st = "expired"
        else:
            st = "available"
        out.append(
            {
                "token_id": t.token_id,
                "org_id": t.org_id,
                "token_prefix": t.token_prefix,
                "intended_device_name": t.intended_device_name,
                "created_by": t.created_by,
                "created_at": _as_utc(t.created_at).isoformat() if t.created_at else None,
                "expires_at": exp.isoformat() if exp else None,
                "used_at": _as_utc(t.used_at).isoformat() if t.used_at else None,
                "used_by_endpoint_id": t.used_by_endpoint_id,
                "status": st,
            }
        )
    return {"tokens": out}


# =============================================================================
# 2. Endpoint Enrollment Handshake
# =============================================================================

@router.post("/enroll", status_code=status.HTTP_201_CREATED)
def enroll_endpoint(
    req: EndpointEnrollRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = db.query(UserAccount).filter(UserAccount.username == req.username.strip(), UserAccount.active.is_(True)).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user credentials for enrollment.")

    tok_hash = _hash_enrollment_token(req.enrollment_token.strip())
    tok = db.query(EnrollmentToken).filter(EnrollmentToken.token_hash == tok_hash).first()
    if not tok:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid enrollment token.")
    if tok.revoked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Enrollment token has been revoked.")
    if tok.used_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Enrollment token has already been used.")
    now = datetime.now(timezone.utc)
    exp = _as_utc(tok.expires_at)
    if exp and exp < now:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Enrollment token has expired.")

    org = db.query(Organization).filter(Organization.org_id == tok.org_id).first()
    emp = (
        db.query(Employee)
        .filter(
            (Employee.id == user.username)
            | (Employee.email.ilike(f"{user.username}@%"))
            | (Employee.name.ilike(user.display_name))
        )
        .first()
    )

    endpoint_id = f"EP-{uuid.uuid4().hex[:10].upper()}"
    raw_cred = f"dkm_ep_{secrets.token_urlsafe(32)}"
    client_ip = req.ip_address or (request.client.host if request.client else None)

    ep = Endpoint(
        endpoint_id=endpoint_id,
        org_id=tok.org_id,
        device_name=sanitize_text_field(req.device_name),
        hostname=sanitize_text_field(req.hostname),
        os_version=sanitize_text_field(req.os_version),
        agent_version=sanitize_text_field(req.agent_version),
        enrolled_user=user.username,
        enrolled_employee_id=emp.id if emp else None,
        status="active",
        monitoring_status="healthy",
        sync_status="synced",
        credential_hash=hash_password(raw_cred),
        credential_prefix=raw_cred[:14],
        last_seen_at=now,
        enrolled_at=now,
        ip_address=client_ip,
        metadata_json=json.dumps({"enrolled_display_name": user.display_name}),
    )
    db.add(ep)
    db.flush()

    tok.used_at = now
    tok.used_by_endpoint_id = endpoint_id

    log_audit(
        db,
        who=user.username,
        role=user.role,
        what="endpoint_enroll",
        object_type="endpoint",
        object_id=endpoint_id,
        after_obj={
            "org_id": tok.org_id,
            "device_name": ep.device_name,
            "hostname": ep.hostname,
            "os_version": ep.os_version,
            "token_id": tok.token_id,
        },
    )
    db.commit()

    return {
        "endpoint_id": ep.endpoint_id,
        "endpoint_credential": raw_cred,
        "org_id": ep.org_id,
        "org_name": org.name if org else "DARKMATTER Enterprise",
        "enrolled_user": ep.enrolled_user,
        "enrolled_employee_id": ep.enrolled_employee_id,
        "status": ep.status,
        "policy_bundle": _build_policy_bundle(db),
    }


# =============================================================================
# 3. Endpoint Heartbeat & Policy Bundle Sync (Endpoint Authenticated)
# =============================================================================

@router.post("/heartbeat")
def endpoint_heartbeat(
    req: EndpointHeartbeatRequest,
    request: Request,
    ep: Endpoint = Depends(get_authenticated_endpoint),
    db: Session = Depends(get_db),
):
    if ep.status == "revoked":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Endpoint has been revoked; monitoring and synchronization are terminated.",
        )

    now = datetime.now(timezone.utc)
    ep.last_seen_at = now
    ep.agent_version = sanitize_text_field(req.agent_version)
    ep.ip_address = req.ip_address or (request.client.host if request.client else ep.ip_address)
    if ep.status == "disabled":
        ep.monitoring_status = "disabled"
        ep.sync_status = req.sync_status
    else:
        ep.status = "active"
        ep.monitoring_status = req.monitoring_status
        ep.sync_status = req.sync_status

    hb = EndpointHeartbeat(
        endpoint_id=ep.endpoint_id,
        recorded_at=now,
        monitoring_status=ep.monitoring_status,
        sync_status=ep.sync_status,
        queue_depth=req.queue_depth,
        cpu_pct=req.cpu_pct,
        memory_mb=req.memory_mb,
        agent_version=ep.agent_version,
        collector_states_json=json.dumps(req.collector_states),
        last_error=req.last_error,
    )
    db.add(hb)
    db.commit()

    bundle = _build_policy_bundle(db)
    return {
        "endpoint_id": ep.endpoint_id,
        "status": ep.status,
        "monitoring_enabled": ep.status == "active",
        "policy_bundle_version": bundle["bundle_version"],
        "server_time": now.isoformat(),
    }


@router.get("/policy-bundle")
def get_endpoint_policy_bundle(
    ep: Endpoint = Depends(get_authenticated_endpoint),
    db: Session = Depends(get_db),
):
    if ep.status == "revoked":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Endpoint has been revoked.")
    bundle = _build_policy_bundle(db)
    bundle["endpoint_status"] = ep.status
    bundle["monitoring_enabled"] = ep.status == "active"
    return bundle


# =============================================================================
# 4. Telemetry Batch Ingestion, Validation, Deduplication & Correlation
# =============================================================================

@router.post("/telemetry")
def ingest_endpoint_telemetry(
    req: TelemetryBatchRequest,
    ep: Endpoint = Depends(get_authenticated_endpoint),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    batch_id = req.batch_id or f"EPB-{uuid.uuid4().hex[:10].upper()}"

    if ep.status in ("revoked", "disabled"):
        for ev in req.events:
            db.add(
                TelemetryIngestRecord(
                    ingest_id=f"ING-{uuid.uuid4().hex[:10].upper()}",
                    endpoint_id=ep.endpoint_id,
                    event_id=ev.event_id,
                    batch_id=batch_id,
                    received_at=now,
                    event_timestamp=ev.timestamp,
                    event_category=ev.event_category,
                    validation_status="rejected_revoked",
                    rejection_reason=f"Endpoint status is '{ep.status}'",
                    raw_payload=json.dumps(ev.model_dump()),
                )
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Telemetry rejected: endpoint '{ep.endpoint_id}' is {ep.status}.",
        )

    # Load correlation dictionaries once per batch
    policies = db.query(Policy).all()
    employees = db.query(Employee).all()
    employees_by_id = {e.id: e for e in employees}
    departments_by_id = {d.id: d for d in db.query(Department).all()}
    roles_by_id = {r.id: r for r in db.query(Role).all()}
    assets = db.query(DataAsset).all()
    assets_by_id = {a.asset_id: a for a in assets}
    assets_by_hash = {a.sha256_hash.lower(): a for a in assets if a.sha256_hash}
    assets_by_name = {a.name.lower(): a for a in assets}

    all_locs = db.query(AssetLocation).all()
    locs_by_asset: dict[str, list[AssetLocation]] = {}
    for loc in all_locs:
        locs_by_asset.setdefault(loc.asset_id, []).append(loc)
    hash_locations_map: dict[str, list[AssetLocation]] = {}
    for a in assets:
        hash_locations_map.setdefault(a.sha256_hash, []).extend(locs_by_asset.get(a.asset_id, []))

    vendors_by_id = {v.vendor_id: v for v in db.query(Vendor).all()}
    vendor_grants_by_vendor: dict[str, list[VendorAccess]] = {}
    for g in db.query(VendorAccess).all():
        vendor_grants_by_vendor.setdefault(g.vendor_id, []).append(g)

    destinations = db.query(Destination).all()
    destinations_by_id = {d.dest_id: d for d in destinations}
    destinations_by_name = {d.name.lower(): d for d in destinations}
    approvals_by_id = {a.approval_id: a for a in db.query(Approval).all()}

    existing_accepted = {
        row[0]
        for row in db.query(TelemetryIngestRecord.event_id)
        .filter(
            TelemetryIngestRecord.endpoint_id == ep.endpoint_id,
            TelemetryIngestRecord.validation_status == "accepted",
        )
        .all()
    }

    accepted = 0
    duplicates = 0
    rejected = 0
    results = []

    for ev in req.events:
        clean_eid = sanitize_text_field(ev.event_id)
        if clean_eid in existing_accepted:
            db.add(
                TelemetryIngestRecord(
                    ingest_id=f"ING-{uuid.uuid4().hex[:10].upper()}",
                    endpoint_id=ep.endpoint_id,
                    event_id=clean_eid,
                    batch_id=batch_id,
                    received_at=now,
                    event_timestamp=ev.timestamp,
                    event_category=ev.event_category,
                    validation_status="duplicate_skipped",
                    rejection_reason="Event already ingested for this endpoint",
                    raw_payload=json.dumps(ev.model_dump()),
                )
            )
            duplicates += 1
            results.append({"event_id": clean_eid, "status": "duplicate_skipped"})
            continue

        try:
            ts_norm = normalize_timestamp(ev.timestamp)
        except ValueError as exc:
            db.add(
                TelemetryIngestRecord(
                    ingest_id=f"ING-{uuid.uuid4().hex[:10].upper()}",
                    endpoint_id=ep.endpoint_id,
                    event_id=clean_eid,
                    batch_id=batch_id,
                    received_at=now,
                    event_timestamp=ev.timestamp,
                    event_category=ev.event_category,
                    validation_status="rejected_invalid",
                    rejection_reason=str(exc),
                    raw_payload=json.dumps(ev.model_dump()),
                )
            )
            rejected += 1
            results.append({"event_id": clean_eid, "status": "rejected_invalid", "reason": str(exc)})
            continue

        # Correlate Actor -> Employee ID if matched
        actor_id = ep.enrolled_employee_id
        if not actor_id and ev.user_context:
            uc = ev.user_context.strip().lower()
            for emp in employees:
                if emp.id.lower() == uc or emp.email.lower() == uc or emp.name.lower() == uc or emp.email.split("@")[0].lower() == uc:
                    actor_id = emp.id
                    break
        if not actor_id:
            actor_id = ep.enrolled_user

        # Correlate Asset -> SHA-256 first, then exact filename
        matched_asset = None
        if ev.file_hash:
            matched_asset = assets_by_hash.get(ev.file_hash.strip().lower())
        if not matched_asset and ev.file_name:
            matched_asset = assets_by_name.get(ev.file_name.strip().lower())

        # Correlate Destination
        dest_id = None
        if ev.destination_hint:
            hint = ev.destination_hint.strip()
            if hint in destinations_by_id:
                dest_id = hint
            elif hint.lower() in destinations_by_name:
                dest_id = destinations_by_name[hint.lower()].dest_id
            else:
                for d in destinations:
                    if hint.lower() in d.name.lower():
                        dest_id = d.dest_id
                        break
        if not dest_id:
            if ev.event_category == "removable_media":
                dest_id = "DEST-USB-REMOVABLE"
            elif ev.event_category == "file_activity":
                dest_id = "DEST-ENDPOINT-LOCAL"

        act_id = f"ACT-EP-{uuid.uuid4().hex[:8].upper()}"
        act = Activity(
            activity_id=act_id,
            timestamp_raw=ev.timestamp,
            timestamp=ts_norm,
            actor_id=actor_id,
            action=sanitize_text_field(ev.action).lower(),
            asset_id=matched_asset.asset_id if matched_asset else None,
            source=sanitize_text_field(ev.source) or ep.device_name,
            destination=dest_id,
            bytes=ev.bytes,
            approval_ref=sanitize_text_field(ev.approval_ref) or None,
            business_purpose=sanitize_text_field(ev.business_purpose) or (f"Endpoint file: {ev.file_name}" if ev.file_name else None),
            raw_payload=json.dumps(ev.model_dump()),
            data_source="endpoint_telemetry",
            endpoint_id=ep.endpoint_id,
            external_event_id=clean_eid,
            process_name=sanitize_text_field(ev.process_name) or None,
            file_path=sanitize_text_field(ev.file_path) or None,
            file_hash=sanitize_text_field(ev.file_hash) or None,
            collection_source=sanitize_text_field(ev.collection_source),
            event_category=ev.event_category,
        )
        db.add(act)
        db.flush()

        eval_res = evaluate_activity(
            activity=act,
            policies=policies,
            employees_by_id=employees_by_id,
            departments_by_id=departments_by_id,
            roles_by_id=roles_by_id,
            assets_by_id=assets_by_id,
            hash_locations_map=hash_locations_map,
            vendors_by_id=vendors_by_id,
            vendor_grants_by_vendor=vendor_grants_by_vendor,
            destinations_by_id=destinations_by_id,
            approvals_by_id=approvals_by_id,
        )

        db.add(
            Decision(
                decision_id=f"DEC-{uuid.uuid4().hex[:10].upper()}",
                activity_id=act.activity_id,
                state=eval_res["state"],
                policy_id=eval_res["policy_id"],
                policy_version=eval_res["policy_version"],
                matched_condition=eval_res["matched_condition"],
                evidence_ids=json.dumps(eval_res["evidence_ids"]),
                uncertainty=json.dumps(eval_res["uncertainty"]),
                recommended_action=eval_res["recommended_action"],
                ownership_status=eval_res["ownership_status"],
                ownership_display=eval_res["ownership_display"],
                six_questions=json.dumps(eval_res["six_questions"]),
            )
        )
        db.add(
            TelemetryIngestRecord(
                ingest_id=f"ING-{uuid.uuid4().hex[:10].upper()}",
                endpoint_id=ep.endpoint_id,
                event_id=clean_eid,
                batch_id=batch_id,
                received_at=now,
                event_timestamp=ts_norm,
                event_category=ev.event_category,
                validation_status="accepted",
                activity_id=act.activity_id,
                raw_payload=json.dumps(ev.model_dump()),
            )
        )
        existing_accepted.add(clean_eid)
        accepted += 1
        results.append(
            {
                "event_id": clean_eid,
                "status": "accepted",
                "activity_id": act.activity_id,
                "decision_state": eval_res["state"],
            }
        )

    ep.last_seen_at = now
    ep.last_sync_at = now
    ep.sync_status = "synced"
    db.commit()

    if accepted > 0:
        rebuild_lineage_edges(db)

    return {
        "batch_id": batch_id,
        "endpoint_id": ep.endpoint_id,
        "accepted": accepted,
        "duplicates_skipped": duplicates,
        "rejected": rejected,
        "results": results,
    }


# =============================================================================
# 5. Administrator & Analyst Endpoint Fleet Management
# =============================================================================

@router.get("")
def list_endpoints(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orgs = {o.org_id: o.name for o in db.query(Organization).all()}
    endpoints = db.query(Endpoint).order_by(Endpoint.enrolled_at.desc()).all()
    items = []
    for ep in endpoints:
        row = _serialize_endpoint(ep, orgs.get(ep.org_id, "DARKMATTER Enterprise"))
        if status_filter and row["status"] != status_filter:
            continue
        if search:
            q = search.strip().lower()
            hay = f"{row['endpoint_id']} {row['device_name']} {row['hostname']} {row['enrolled_user'] or ''} {row['os_version']}".lower()
            if q not in hay:
                continue
        items.append(row)
    return {"total": len(items), "endpoints": items}


@router.get("/{endpoint_id}")
def get_endpoint_detail(
    endpoint_id: str,
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail=f"Endpoint '{endpoint_id}' not found.")
    org = db.query(Organization).filter(Organization.org_id == ep.org_id).first()
    heartbeats = (
        db.query(EndpointHeartbeat)
        .filter(EndpointHeartbeat.endpoint_id == endpoint_id)
        .order_by(EndpointHeartbeat.id.desc())
        .limit(20)
        .all()
    )
    ingest_total = db.query(TelemetryIngestRecord).filter(TelemetryIngestRecord.endpoint_id == endpoint_id).count()
    ingest_accepted = (
        db.query(TelemetryIngestRecord)
        .filter(TelemetryIngestRecord.endpoint_id == endpoint_id, TelemetryIngestRecord.validation_status == "accepted")
        .count()
    )
    ingest_rejected = (
        db.query(TelemetryIngestRecord)
        .filter(TelemetryIngestRecord.endpoint_id == endpoint_id, TelemetryIngestRecord.validation_status != "accepted")
        .count()
    )

    detail = _serialize_endpoint(ep, org.name if org else "DARKMATTER Enterprise")
    detail["heartbeats"] = [
        {
            "id": h.id,
            "recorded_at": _as_utc(h.recorded_at).isoformat() if h.recorded_at else None,
            "monitoring_status": h.monitoring_status,
            "sync_status": h.sync_status,
            "queue_depth": h.queue_depth,
            "cpu_pct": h.cpu_pct,
            "memory_mb": h.memory_mb,
            "agent_version": h.agent_version,
            "collector_states": json.loads(h.collector_states_json or "{}"),
            "last_error": h.last_error,
        }
        for h in heartbeats
    ]
    detail["telemetry_summary"] = {
        "total_received": ingest_total,
        "accepted": ingest_accepted,
        "duplicates_or_rejected": ingest_rejected,
    }
    return detail


@router.get("/{endpoint_id}/activities")
def get_endpoint_activities(
    endpoint_id: str,
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail=f"Endpoint '{endpoint_id}' not found.")
    acts = (
        db.query(Activity)
        .filter(Activity.endpoint_id == endpoint_id)
        .order_by(Activity.timestamp.desc())
        .limit(100)
        .all()
    )
    decisions = {d.activity_id: d for d in db.query(Decision).filter(Decision.activity_id.in_([a.activity_id for a in acts])).all()} if acts else {}
    return {
        "endpoint_id": endpoint_id,
        "total": len(acts),
        "items": [
            {
                "activity_id": a.activity_id,
                "timestamp": a.timestamp,
                "action": a.action,
                "asset_id": a.asset_id,
                "destination": a.destination,
                "bytes": a.bytes,
                "process_name": a.process_name,
                "file_path": a.file_path,
                "collection_source": a.collection_source,
                "event_category": a.event_category,
                "decision_state": decisions[a.activity_id].state if a.activity_id in decisions else "insufficient_evidence",
            }
            for a in acts
        ],
    }


@router.post("/{endpoint_id}/disable")
def disable_endpoint(
    endpoint_id: str,
    req: EndpointActionRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Endpoint not found.")
    if ep.status == "revoked":
        raise HTTPException(status_code=409, detail="Revoked endpoints cannot be disabled or re-enabled.")
    before = {"status": ep.status, "monitoring_status": ep.monitoring_status}
    ep.status = "disabled"
    ep.monitoring_status = "disabled"
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="endpoint_disable",
        object_type="endpoint",
        object_id=endpoint_id,
        before_obj=before,
        after_obj={"status": ep.status, "reason": req.reason},
    )
    db.commit()
    return _serialize_endpoint(ep)


@router.post("/{endpoint_id}/enable")
def enable_endpoint(
    endpoint_id: str,
    req: EndpointActionRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Endpoint not found.")
    if ep.status == "revoked":
        raise HTTPException(status_code=409, detail="Revoked endpoints cannot be re-enabled; generate a new enrollment token.")
    before = {"status": ep.status, "monitoring_status": ep.monitoring_status}
    ep.status = "active"
    ep.monitoring_status = "healthy"
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="endpoint_enable",
        object_type="endpoint",
        object_id=endpoint_id,
        before_obj=before,
        after_obj={"status": ep.status, "reason": req.reason},
    )
    db.commit()
    return _serialize_endpoint(ep)


@router.post("/{endpoint_id}/revoke")
def revoke_endpoint(
    endpoint_id: str,
    req: EndpointActionRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    ep = db.query(Endpoint).filter(Endpoint.endpoint_id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Endpoint not found.")
    now = datetime.now(timezone.utc)
    before = {"status": ep.status}
    ep.status = "revoked"
    ep.monitoring_status = "disabled"
    ep.sync_status = "offline"
    ep.revoked_at = now
    ep.revoked_by = admin.username
    ep.revoke_reason = req.reason
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="endpoint_revoke",
        object_type="endpoint",
        object_id=endpoint_id,
        before_obj=before,
        after_obj={"status": "revoked", "reason": req.reason, "revoked_at": now.isoformat()},
    )
    db.commit()
    return _serialize_endpoint(ep)
