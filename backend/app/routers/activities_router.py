import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.decision_engine import evaluate_all_activities
from app.graph_builder import rebuild_lineage_edges
from app.models import (
    Activity,
    Case,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Endpoint,
    RawActivityImport,
    Role,
    SystemSetting,
    UserAccount,
    Vendor,
)
from app.schemas import RetentionUpdateRequest
from app.seed_loader import log_audit, parse_and_import_activities

router = APIRouter(prefix="/api/activities", tags=["Activities & Decisions"])


def _serialize_activity_row(
    act: Activity,
    dec: Decision | None,
    employees: dict[str, Employee],
    departments: dict[str, Department],
    roles: dict[str, Role],
    assets: dict[str, DataAsset],
    vendors: dict[str, Vendor],
    destinations: dict[str, Destination],
    cases_by_act: dict[str, Case],
    endpoints_by_id: dict[str, Endpoint] | None = None,
) -> dict:
    emp = employees.get(act.actor_id) if act.actor_id else None
    vnd = vendors.get(act.actor_id) if act.actor_id else None
    dept = departments.get(emp.department_id) if emp else None
    role = roles.get(emp.role_id) if emp else None
    asset = assets.get(act.asset_id) if act.asset_id else None
    dest = destinations.get(act.destination) if act.destination else None
    case = cases_by_act.get(act.activity_id)
    ep = (endpoints_by_id or {}).get(act.endpoint_id) if act.endpoint_id else None

    return {
        "activity_id": act.activity_id,
        "data_source": act.data_source or "seed_demo",
        "endpoint_id": act.endpoint_id,
        "device_name": ep.device_name if ep else None,
        "process_name": act.process_name,
        "file_path": act.file_path,
        "file_hash": act.file_hash,
        "collection_source": act.collection_source,
        "event_category": act.event_category,
        "timestamp": act.timestamp,
        "timestamp_raw": act.timestamp_raw,
        "actor_id": act.actor_id,
        "actor_name": emp.name if emp else (vnd.name if vnd else (act.actor_id or "Unknown")),
        "actor_type": "employee" if emp else ("vendor" if vnd else "unknown"),
        "department_id": emp.department_id if emp else None,
        "department_name": dept.name if dept else ("Third-Party Vendor" if vnd else "Unknown"),
        "role_name": role.name if role else ("Vendor" if vnd else "Unknown"),
        "action": act.action,
        "asset_id": act.asset_id,
        "asset_name": asset.name if asset else "Unknown",
        "classification": asset.classification if asset else "Unknown",
        "source": act.source,
        "destination": act.destination,
        "destination_name": dest.name if dest else (act.destination or "Missing"),
        "destination_type": dest.type if dest else "unknown",
        "destination_approved": dest.approved if dest else False,
        "bytes": act.bytes,
        "approval_ref": act.approval_ref,
        "business_purpose": act.business_purpose,
        "decision_id": dec.decision_id if dec else None,
        "decision_state": dec.state if dec else "insufficient_evidence",
        "policy_id": dec.policy_id if dec else None,
        "policy_version": dec.policy_version if dec else None,
        "matched_condition": dec.matched_condition if dec else None,
        "ownership_status": dec.ownership_status if dec else "unresolved_missing",
        "ownership_display": dec.ownership_display if dec else "Unresolved",
        "recommended_action": dec.recommended_action if dec else "",
        "evidence_ids": json.loads(dec.evidence_ids) if dec else [],
        "uncertainty": json.loads(dec.uncertainty) if dec else [],
        "six_questions": json.loads(dec.six_questions) if dec else {},
        "case_id": case.case_id if case else None,
        "case_status": case.status if case else None,
        "reviewer_override_state": case.reviewer_override_state if case else None,
    }


@router.get("")
def list_activities(
    search: str | None = Query(default=None),
    user: str | None = Query(default=None),
    department: str | None = Query(default=None),
    asset: str | None = Query(default=None),
    destination: str | None = Query(default=None),
    action: str | None = Query(default=None),
    state: str | None = Query(default=None),
    data_source: str | None = Query(default=None),
    endpoint_id: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    employees = {e.id: e for e in db.query(Employee).all()}
    departments = {d.id: d for d in db.query(Department).all()}
    roles = {r.id: r for r in db.query(Role).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    vendors = {v.vendor_id: v for v in db.query(Vendor).all()}
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    decisions = {d.activity_id: d for d in db.query(Decision).all()}
    cases_by_act = {c.activity_id: c for c in db.query(Case).all()}
    endpoints_by_id = {ep.endpoint_id: ep for ep in db.query(Endpoint).all()}

    rows = []
    for act in db.query(Activity).order_by(Activity.timestamp.desc(), Activity.activity_id.asc()).all():
        item = _serialize_activity_row(
            act, decisions.get(act.activity_id), employees, departments, roles, assets, vendors, destinations, cases_by_act, endpoints_by_id
        )
        if data_source and item["data_source"] != data_source:
            continue
        if endpoint_id and item["endpoint_id"] != endpoint_id:
            continue
        if state and item["decision_state"] != state:
            continue
        if user and user.lower() not in (item["actor_id"] or "").lower() and user.lower() not in item["actor_name"].lower():
            continue
        if department and item["department_id"] != department and department.lower() not in item["department_name"].lower():
            continue
        if asset and asset.lower() not in (item["asset_id"] or "").lower() and asset.lower() not in item["asset_name"].lower():
            continue
        if destination and destination.lower() not in (item["destination"] or "").lower() and destination.lower() not in item["destination_name"].lower():
            continue
        if action and (item["action"] or "").lower() != action.lower():
            continue
        if date_from and item["timestamp"][:10] < date_from:
            continue
        if date_to and item["timestamp"][:10] > date_to:
            continue
        if search:
            q = search.lower()
            haystack = " ".join([
                item["activity_id"],
                item["actor_name"],
                item["actor_id"] or "",
                item["asset_name"],
                item["asset_id"] or "",
                item["destination_name"],
                item["decision_state"],
                item["business_purpose"] or "",
                item["policy_id"] or "",
            ]).lower()
            if q not in haystack:
                continue
        rows.append(item)

    return {"total": len(rows), "items": rows}


@router.get("/retention")
def get_retention(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == "retention_days").first()
    imports = db.query(RawActivityImport).order_by(RawActivityImport.imported_at.desc()).limit(25).all()
    return {
        "retention_days": int(setting.value) if setting else 90,
        "updated_by": setting.updated_by if setting else "system",
        "recent_imports": [
            {
                "raw_id": r.raw_id,
                "batch_id": r.batch_id,
                "source_filename": r.source_filename,
                "parse_status": r.parse_status,
                "error_detail": r.error_detail,
                "imported_by": r.imported_by,
                "imported_at": r.imported_at.isoformat() if r.imported_at else None,
            }
            for r in imports
        ],
    }


@router.put("/retention")
def update_retention(
    req: RetentionUpdateRequest,
    current_user: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == "retention_days").first()
    before_days = int(setting.value) if setting else 90
    if setting:
        setting.value = str(req.retention_days)
        setting.updated_by = current_user.username
    else:
        db.add(SystemSetting(key="retention_days", value=str(req.retention_days), updated_by=current_user.username))

    purged_count = 0
    if req.purge_expired:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=req.retention_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        old_acts = db.query(Activity).filter(Activity.timestamp < cutoff).all()
        for a in old_acts:
            db.query(Decision).filter(Decision.activity_id == a.activity_id).delete()
            db.delete(a)
            purged_count += 1
        if purged_count > 0:
            rebuild_lineage_edges(db)

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="retention",
        object_type="system_setting",
        object_id="retention_days",
        before_obj={"retention_days": before_days},
        after_obj={"retention_days": req.retention_days, "purged_count": purged_count},
    )
    db.commit()
    return {"retention_days": req.retention_days, "purged_count": purged_count}


@router.get("/{activity_id}")
def get_activity_detail(
    activity_id: str,
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = db.query(Activity).filter(Activity.activity_id == activity_id).first()
    if not act:
        raise HTTPException(status_code=404, detail=f"Activity {activity_id} not found")

    employees = {e.id: e for e in db.query(Employee).all()}
    departments = {d.id: d for d in db.query(Department).all()}
    roles = {r.id: r for r in db.query(Role).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    vendors = {v.vendor_id: v for v in db.query(Vendor).all()}
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    dec = db.query(Decision).filter(Decision.activity_id == activity_id).first()
    case = db.query(Case).filter(Case.activity_id == activity_id).first()
    endpoints_by_id = {ep.endpoint_id: ep for ep in db.query(Endpoint).all()}

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="evidence_view",
        object_type="activity",
        object_id=activity_id,
    )
    db.commit()

    detail = _serialize_activity_row(act, dec, employees, departments, roles, assets, vendors, destinations, {activity_id: case} if case else {}, endpoints_by_id)
    detail["raw_payload"] = act.raw_payload
    return detail


@router.post("/import")
async def import_activities(
    file: UploadFile = File(...),
    current_user: UserAccount = Depends(require_roles(["admin", "analyst", "reviewer"])),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        result = parse_and_import_activities(
            db,
            content_bytes=content,
            filename=file.filename or "upload.csv",
            imported_by=current_user.username,
            role=current_user.role,
            allow_seed_ids=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    return {"import_summary": result, "decision_counts": counts}
