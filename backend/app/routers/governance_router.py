import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.graph_builder import build_graph_payload
from app.models import (
    Activity,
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
    return {"employees": rows, "departments": [{"id": d.id, "name": d.name, "risk_tier": d.risk_tier} for d in departments.values()]}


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
    return {"vendors": out}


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

    for act in db.query(Activity).all():
        if act.destination not in ai_dests:
            continue
        dest = ai_dests[act.destination]
        dec = decisions.get(act.activity_id)
        asset = assets.get(act.asset_id) if act.asset_id else None
        emp = employees.get(act.actor_id) if act.actor_id else None
        cls_name = asset.classification if asset else "Unknown"

        svc = by_service.setdefault(
            dest.dest_id,
            {"dest_id": dest.dest_id, "name": dest.name, "approved": dest.approved, "total_events": 0, "unapproved_sensitive": 0},
        )
        svc["total_events"] += 1
        if not dest.approved and cls_name in ("Restricted", "Confidential"):
            svc["unapproved_sensitive"] += 1
        by_classification[cls_name] = by_classification.get(cls_name, 0) + 1

        events.append(
            {
                "activity_id": act.activity_id,
                "timestamp": act.timestamp,
                "actor_name": emp.name if emp else (act.actor_id or "Unknown"),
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
