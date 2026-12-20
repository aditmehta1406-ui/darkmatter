import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.decision_engine import evaluate_all_activities
from app.graph_builder import build_graph_payload, rebuild_lineage_edges
from app.models import (
    Activity,
    Approval,
    AssetLocation,
    AuditLog,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Role,
    UserAccount,
    Vendor,
    VendorAccess,
)
from app.schemas import (
    ApprovalUpsertRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
    VendorGrantCreateRequest,
    VendorGrantRevokeRequest,
    VendorUpsertRequest,
)
from app.seed_loader import log_audit, normalize_timestamp

router = APIRouter(prefix="/api", tags=["Governance Modules"])


@router.get("/access-map")
def access_map(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    departments = {d.id: d for d in db.query(Department).all()}
    roles = {r.id: r for r in db.query(Role).all()}
    employees = db.query(Employee).all()
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    decisions = {d.activity_id: d for d in db.query(Decision).all()}
    activities = db.query(Activity).all()

    emp_activity_map: dict[str, list[dict]] = {}
    for act in activities:
        if act.actor_id:
            dec = decisions.get(act.activity_id)
            asset = assets.get(act.asset_id) if act.asset_id else None
            emp_activity_map.setdefault(act.actor_id, []).append(
                {
                    "activity_id": act.activity_id,
                    "classification": asset.classification if asset else "Unknown",
                    "bytes": act.bytes or 0,
                    "state": dec.state if dec else "insufficient_evidence",
                    "policy_id": dec.policy_id if dec else None,
                }
            )

    rows = []
    for emp in employees:
        role = roles.get(emp.role_id)
        dept = departments.get(emp.department_id)
        allowed = json.loads(role.allowed_classifications) if role else []
        baseline_mb = role.baseline_download_mb if role else 0
        acts = emp_activity_map.get(emp.id, [])
        max_mb = round(max((a["bytes"] for a in acts), default=0) / 1_000_000, 2)
        excessive = any(a["bytes"] > baseline_mb * 1_000_000 for a in acts)
        role_mismatch = any(a["classification"] not in allowed and a["classification"] != "Unknown" for a in acts)
        violations = sum(1 for a in acts if a["state"] == "likely_violation")
        rows.append(
            {
                "employee_id": emp.id,
                "name": emp.name,
                "email": emp.email,
                "department": dept.name if dept else emp.department_id,
                "department_id": emp.department_id,
                "role_id": emp.role_id,
                "role": role.name if role else emp.role_id,
                "groups": json.loads(emp.groups or "[]"),
                "allowed_classifications": allowed,
                "baseline_download_mb": baseline_mb,
                "max_observed_mb": max_mb,
                "activity_count": len(acts),
                "violations": violations,
                "excessive_access": excessive,
                "role_inconsistent": role_mismatch,
            }
        )
    return {
        "employees": rows,
        "departments": [{"id": d.id, "name": d.name, "risk_tier": d.risk_tier} for d in departments.values()],
        "roles": [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "baseline_download_mb": r.baseline_download_mb,
                "allowed_classifications": json.loads(r.allowed_classifications or "[]"),
            }
            for r in roles.values()
        ],
    }


def _serialize_role(r: Role, employee_count: int) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "description": r.description,
        "baseline_download_mb": r.baseline_download_mb,
        "allowed_classifications": json.loads(r.allowed_classifications or "[]"),
        "employee_count": employee_count,
    }


@router.get("/roles")
def list_roles(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    counts: dict[str, int] = {}
    for emp in db.query(Employee).all():
        counts[emp.role_id] = counts.get(emp.role_id, 0) + 1
    roles = db.query(Role).order_by(Role.id.asc()).all()
    return {"roles": [_serialize_role(r, counts.get(r.id, 0)) for r in roles]}


@router.post("/roles", status_code=201)
def create_role(
    req: RoleCreateRequest,
    current_user: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    rid = (req.id or f"ROLE-{uuid.uuid4().hex[:6].upper()}").strip()
    if db.query(Role).filter(Role.id == rid).first():
        raise HTTPException(status_code=409, detail=f"Role {rid} already exists")
    if db.query(Role).filter(Role.name == req.name.strip()).first():
        raise HTTPException(status_code=409, detail=f"Role name '{req.name}' already exists")

    role = Role(
        id=rid,
        name=req.name.strip(),
        description=req.description.strip(),
        baseline_download_mb=req.baseline_download_mb,
        allowed_classifications=json.dumps(req.allowed_classifications),
    )
    db.add(role)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="create",
        object_type="role",
        object_id=rid,
        after_obj={
            "name": role.name,
            "baseline_download_mb": role.baseline_download_mb,
            "allowed_classifications": req.allowed_classifications,
        },
    )
    db.commit()
    return {"role": _serialize_role(role, 0)}


@router.put("/roles/{role_id}")
def update_role(
    role_id: str,
    req: RoleUpdateRequest,
    current_user: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail=f"Role {role_id} not found")

    conflict = db.query(Role).filter(Role.name == req.name.strip(), Role.id != role_id).first()
    if conflict:
        raise HTTPException(status_code=409, detail=f"Role name '{req.name}' already exists")

    before = {
        "name": role.name,
        "description": role.description,
        "baseline_download_mb": role.baseline_download_mb,
        "allowed_classifications": json.loads(role.allowed_classifications or "[]"),
    }

    role.name = req.name.strip()
    role.description = req.description.strip()
    role.baseline_download_mb = req.baseline_download_mb
    role.allowed_classifications = json.dumps(req.allowed_classifications)

    after = {
        "name": role.name,
        "description": role.description,
        "baseline_download_mb": role.baseline_download_mb,
        "allowed_classifications": req.allowed_classifications,
    }
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="role",
        object_id=role_id,
        before_obj=before,
        after_obj=after,
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    emp_count = db.query(Employee).filter(Employee.role_id == role_id).count()
    return {"role": _serialize_role(role, emp_count), "decision_counts": counts}


@router.get("/vendors")
def third_party_exposure(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vendors = db.query(Vendor).all()
    grants = db.query(VendorAccess).all()
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    activities = db.query(Activity).all()
    decisions = {d.activity_id: d for d in db.query(Decision).all()}

    grants_by_vendor: dict[str, list[dict]] = {}
    for g in grants:
        grants_by_vendor.setdefault(g.vendor_id, []).append(
            {
                "grant_id": g.grant_id,
                "asset_workspace": g.asset_workspace,
                "granted_on": g.granted_on,
                "revoked_on": g.revoked_on,
            }
        )

    out = []
    for v in vendors:
        ext = json.loads(v.extension_record) if v.extension_record else None
        effective_end = ext["extended_until"] if ext and ext.get("extended_until") else v.contract_end
        approved_dest_ids = json.loads(v.approved_destinations or "[]")
        related_acts = []
        post_end_flags = 0

        for act in activities:
            dest = destinations.get(act.destination) if act.destination else None
            is_vendor_act = act.actor_id == v.vendor_id or (
                dest and (dest.dest_id in approved_dest_ids or dest.dest_id == f"DEST-{v.vendor_id}")
            )
            if not is_vendor_act:
                continue
            dec = decisions.get(act.activity_id)
            act_date = act.timestamp[:10]
            after_contract = act_date > v.contract_end
            after_effective = act_date > effective_end
            if after_effective:
                post_end_flags += 1
            related_acts.append(
                {
                    "activity_id": act.activity_id,
                    "timestamp": act.timestamp,
                    "actor_id": act.actor_id,
                    "action": act.action,
                    "asset_id": act.asset_id,
                    "destination": act.destination,
                    "decision_state": dec.state if dec else "insufficient_evidence",
                    "policy_id": dec.policy_id if dec else None,
                    "after_original_contract_end": after_contract,
                    "after_effective_end": after_effective,
                }
            )

        out.append(
            {
                "vendor_id": v.vendor_id,
                "name": v.name,
                "description": getattr(v, "description", "") or "",
                "contract_start": v.contract_start,
                "contract_end": v.contract_end,
                "effective_end": effective_end,
                "extension_record": ext,
                "dsa_flag": v.dsa_flag,
                "approved_destinations": approved_dest_ids,
                "grants": grants_by_vendor.get(v.vendor_id, []),
                "post_end_access_count": post_end_flags,
                "activities": related_acts,
            }
        )
    dests_out = [
        {"dest_id": d.dest_id, "name": d.name, "type": d.type, "approved": d.approved}
        for d in destinations.values()
        if d.type in ("vendor", "cloud")
    ]
    return {"vendors": out, "available_destinations": dests_out}


def _validate_vendor_extension(ext: dict | None, contract_end: str) -> str | None:
    if not ext:
        return None
    ext_until = str(ext.get("extended_until") or "").strip()
    if not ext_until:
        raise HTTPException(status_code=400, detail="extension_record must include extended_until (YYYY-MM-DD)")
    if ext_until < contract_end:
        raise HTTPException(status_code=400, detail="extended_until must not precede contract_end")
    return json.dumps(
        {
            "extended_until": ext_until,
            "approval_id": str(ext.get("approval_id") or "").strip() or None,
            "reason": str(ext.get("reason") or "").strip(),
        }
    )


@router.post("/vendors", status_code=201)
def create_vendor(
    req: VendorUpsertRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    vid = (req.vendor_id or f"VND-{uuid.uuid4().hex[:6].upper()}").strip()
    if db.query(Vendor).filter(Vendor.vendor_id == vid).first():
        raise HTTPException(status_code=409, detail=f"Vendor {vid} already exists")

    valid_dests = {d.dest_id for d in db.query(Destination).all()}
    unknown_dests = [d for d in req.approved_destinations if d not in valid_dests]
    if unknown_dests:
        raise HTTPException(status_code=400, detail=f"Unknown destination IDs: {unknown_dests}")

    ext_json = _validate_vendor_extension(req.extension_record, req.contract_end)
    v = Vendor(
        vendor_id=vid,
        name=req.name.strip(),
        description=req.description.strip(),
        contract_start=req.contract_start,
        contract_end=req.contract_end,
        dsa_flag=req.dsa_flag,
        approved_destinations=json.dumps(list(dict.fromkeys(req.approved_destinations))),
        extension_record=ext_json,
    )
    db.add(v)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="create",
        object_type="vendor",
        object_id=vid,
        after_obj={"name": v.name, "contract_end": v.contract_end, "dsa_flag": v.dsa_flag},
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    return {"vendor_id": vid, "decision_counts": counts}


@router.put("/vendors/{vendor_id}")
def update_vendor(
    vendor_id: str,
    req: VendorUpsertRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    v = db.query(Vendor).filter(Vendor.vendor_id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail=f"Vendor {vendor_id} not found")

    valid_dests = {d.dest_id for d in db.query(Destination).all()}
    unknown_dests = [d for d in req.approved_destinations if d not in valid_dests]
    if unknown_dests:
        raise HTTPException(status_code=400, detail=f"Unknown destination IDs: {unknown_dests}")

    ext_json = _validate_vendor_extension(req.extension_record, req.contract_end)
    before = {
        "name": v.name,
        "description": getattr(v, "description", "") or "",
        "contract_start": v.contract_start,
        "contract_end": v.contract_end,
        "dsa_flag": v.dsa_flag,
        "approved_destinations": json.loads(v.approved_destinations or "[]"),
        "extension_record": json.loads(v.extension_record) if v.extension_record else None,
    }

    v.name = req.name.strip()
    v.description = req.description.strip()
    v.contract_start = req.contract_start
    v.contract_end = req.contract_end
    v.dsa_flag = req.dsa_flag
    v.approved_destinations = json.dumps(list(dict.fromkeys(req.approved_destinations)))
    v.extension_record = ext_json

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="vendor",
        object_id=vendor_id,
        before_obj=before,
        after_obj={
            "name": v.name,
            "contract_end": v.contract_end,
            "dsa_flag": v.dsa_flag,
            "extension_record": json.loads(ext_json) if ext_json else None,
        },
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    return {"vendor_id": vendor_id, "decision_counts": counts}


@router.post("/vendors/{vendor_id}/grants", status_code=201)
def create_vendor_grant(
    vendor_id: str,
    req: VendorGrantCreateRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    v = db.query(Vendor).filter(Vendor.vendor_id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail=f"Vendor {vendor_id} not found")
    gid = f"GRANT-{uuid.uuid4().hex[:6].upper()}"
    grant = VendorAccess(
        grant_id=gid,
        vendor_id=vendor_id,
        asset_workspace=req.asset_workspace.strip(),
        granted_on=req.granted_on,
        revoked_on=None,
    )
    db.add(grant)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="create",
        object_type="vendor_access",
        object_id=gid,
        after_obj={"vendor_id": vendor_id, "asset_workspace": grant.asset_workspace, "granted_on": grant.granted_on},
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    return {"grant_id": gid, "decision_counts": counts}


@router.patch("/vendors/grants/{grant_id}/revoke")
def revoke_vendor_grant(
    grant_id: str,
    req: VendorGrantRevokeRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    grant = db.query(VendorAccess).filter(VendorAccess.grant_id == grant_id).first()
    if not grant:
        raise HTTPException(status_code=404, detail=f"Grant {grant_id} not found")
    if req.revoked_on < grant.granted_on:
        raise HTTPException(status_code=400, detail="revoked_on cannot precede granted_on")

    before = {"revoked_on": grant.revoked_on}
    grant.revoked_on = req.revoked_on
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="vendor_access",
        object_id=grant_id,
        before_obj=before,
        after_obj={"revoked_on": grant.revoked_on},
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    return {"grant_id": grant_id, "revoked_on": grant.revoked_on, "decision_counts": counts}


def _serialize_approval(a: Approval) -> dict:
    return {
        "approval_id": a.approval_id,
        "scope": json.loads(a.scope or "{}"),
        "valid_from": a.valid_from,
        "valid_to": a.valid_to,
        "approver": a.approver,
        "reason": a.reason,
        "status": getattr(a, "status", None) or "active",
        "evidence_refs": json.loads(getattr(a, "evidence_refs", "[]") or "[]"),
    }


@router.get("/approvals")
def list_approvals(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = db.query(Approval).order_by(Approval.approval_id.asc()).all()
    return {"approvals": [_serialize_approval(a) for a in items]}


@router.post("/approvals", status_code=201)
def create_approval(
    req: ApprovalUpsertRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    try:
        vf_norm = normalize_timestamp(req.valid_from)
        vt_norm = normalize_timestamp(req.valid_to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if vt_norm < vf_norm:
        raise HTTPException(status_code=400, detail="valid_to must not precede valid_from")
    if not req.scope:
        raise HTTPException(status_code=400, detail="Approval scope must specify at least one target attribute")

    aid = (req.approval_id or f"APP-{uuid.uuid4().hex[:6].upper()}").strip()
    if db.query(Approval).filter(Approval.approval_id == aid).first():
        raise HTTPException(status_code=409, detail=f"Approval {aid} already exists")

    appr = Approval(
        approval_id=aid,
        scope=json.dumps(req.scope),
        valid_from=vf_norm,
        valid_to=vt_norm,
        approver=req.approver.strip(),
        reason=req.reason.strip(),
        status=req.status,
        evidence_refs=json.dumps([r.strip() for r in req.evidence_refs if r.strip()]),
    )
    db.add(appr)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="create",
        object_type="approval",
        object_id=aid,
        after_obj=_serialize_approval(appr),
    )
    db.commit()
    counts = evaluate_all_activities(db)
    return {"approval": _serialize_approval(appr), "decision_counts": counts}


@router.put("/approvals/{approval_id}")
def update_approval(
    approval_id: str,
    req: ApprovalUpsertRequest,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    appr = db.query(Approval).filter(Approval.approval_id == approval_id).first()
    if not appr:
        raise HTTPException(status_code=404, detail=f"Approval {approval_id} not found")
    try:
        vf_norm = normalize_timestamp(req.valid_from)
        vt_norm = normalize_timestamp(req.valid_to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if vt_norm < vf_norm:
        raise HTTPException(status_code=400, detail="valid_to must not precede valid_from")
    if not req.scope:
        raise HTTPException(status_code=400, detail="Approval scope must specify at least one target attribute")

    before = _serialize_approval(appr)
    appr.scope = json.dumps(req.scope)
    appr.valid_from = vf_norm
    appr.valid_to = vt_norm
    appr.approver = req.approver.strip()
    appr.reason = req.reason.strip()
    appr.status = req.status
    appr.evidence_refs = json.dumps([r.strip() for r in req.evidence_refs if r.strip()])

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="approval",
        object_id=approval_id,
        before_obj=before,
        after_obj=_serialize_approval(appr),
    )
    db.commit()
    counts = evaluate_all_activities(db)
    return {"approval": _serialize_approval(appr), "decision_counts": counts}


@router.get("/shadow-ai")
def shadow_ai_governance(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    employees = {e.id: e for e in db.query(Employee).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    decisions = {d.activity_id: d for d in db.query(Decision).all()}

    ai_dests = {k: d for k, d in destinations.items() if d.type == "AI"}
    events = []
    by_service: dict[str, dict] = {}
    by_classification: dict[str, int] = {}
    by_action: dict[str, int] = {}

    for act in db.query(Activity).all():
        if act.destination not in ai_dests:
            continue
        dest = ai_dests[act.destination]
        dec = decisions.get(act.activity_id)
        asset = assets.get(act.asset_id) if act.asset_id else None
        emp = employees.get(act.actor_id) if act.actor_id else None
        cls_name = asset.classification if asset else "Unknown"
        act_name = act.action or "unknown"

        svc = by_service.setdefault(
            dest.dest_id,
            {"dest_id": dest.dest_id, "name": dest.name, "approved": dest.approved, "total_events": 0, "unapproved_sensitive": 0},
        )
        svc["total_events"] += 1
        if not dest.approved and cls_name in ("Restricted", "Confidential"):
            svc["unapproved_sensitive"] += 1
        by_classification[cls_name] = by_classification.get(cls_name, 0) + 1
        by_action[act_name] = by_action.get(act_name, 0) + 1

        events.append(
            {
                "activity_id": act.activity_id,
                "timestamp": act.timestamp,
                "actor_name": emp.name if emp else (act.actor_id or "Unknown"),
                "action": act_name,
                "asset_id": act.asset_id,
                "asset_name": asset.name if asset else "Unknown",
                "classification": cls_name,
                "destination_id": dest.dest_id,
                "destination_name": dest.name,
                "approved": dest.approved,
                "bytes": act.bytes,
                "decision_state": dec.state if dec else "insufficient_evidence",
                "policy_id": dec.policy_id if dec else None,
            }
        )

    return {
        "ai_services": list(by_service.values()),
        "by_classification": [{"classification": k, "count": v} for k, v in by_classification.items()],
        "by_action": [{"action": k, "count": v} for k, v in by_action.items()],
        "events": events,
    }


@router.get("/ownership")
def data_ownership(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    employees = {e.id: e for e in db.query(Employee).all()}
    locs_by_asset: dict[str, list[str]] = {}
    for loc in db.query(AssetLocation).all():
        locs_by_asset.setdefault(loc.asset_id, []).append(loc.location_name)

    assets_out = []
    for a in db.query(DataAsset).order_by(DataAsset.asset_id.asc()).all():
        conflicts = json.loads(a.conflicting_owner_ids or "[]")
        if len(set(conflicts)) >= 2:
            status = "unresolved_conflicting"
            owner_display = "Unresolved"
            conflict_detail = [f"{employees[eid].name} ({eid})" if eid in employees else eid for eid in conflicts]
        elif not a.owner_id:
            status = "unresolved_missing"
            owner_display = "Unresolved"
            conflict_detail = []
        else:
            status = "resolved"
            owner_emp = employees.get(a.owner_id)
            owner_display = f"{owner_emp.name} ({a.owner_id})" if owner_emp else a.owner_id
            conflict_detail = []

        cust_emp = employees.get(a.custodian_id) if a.custodian_id else None
        cust_display = f"{cust_emp.name} ({a.custodian_id})" if cust_emp else (a.custodian_id or "None")
        locs = sorted(set(locs_by_asset.get(a.asset_id, [a.location])))
        assets_out.append(
            {
                "asset_id": a.asset_id,
                "name": a.name,
                "classification": a.classification,
                "ownership_status": status,
                "owner_display": owner_display,
                "custodian_display": cust_display,
                "conflicting_sources": conflict_detail,
                "sha256_hash": a.sha256_hash,
                "primary_location": a.location,
                "all_locations": locs,
                "duplicate_exposed": len(locs) > 2,
            }
        )

    return {
        "total_assets": len(assets_out),
        "unresolved_count": sum(1 for a in assets_out if a["ownership_status"] != "resolved"),
        "assets": assets_out,
    }


@router.get("/graph")
def data_movement_graph(
    state: str | None = Query(default=None),
    asset_id: str | None = Query(default=None),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_graph_payload(db, filter_state=state, filter_asset_id=asset_id)


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": l.id,
                "timestamp": l.timestamp.isoformat() if l.timestamp else None,
                "who": l.who,
                "role": l.role,
                "what": l.what,
                "object_type": l.object_type,
                "object_id": l.object_id,
                "before_json": json.loads(l.before_json) if l.before_json else None,
                "after_json": json.loads(l.after_json) if l.after_json else None,
            }
            for l in logs
        ]
    }
