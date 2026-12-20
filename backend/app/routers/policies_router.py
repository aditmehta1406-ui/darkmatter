import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.decision_engine import evaluate_all_activities
from app.graph_builder import rebuild_lineage_edges
from app.models import Policy, PolicyVersion, UserAccount
from app.schemas import PolicyCreateOrUpdateV2
from app.seed_loader import log_audit

router = APIRouter(prefix="/api/policies", tags=["Policy Rule Library"])


def _clean_scope_list(items: list[str] | None) -> list[str]:
    return list(dict.fromkeys(str(x).strip() for x in (items or []) if str(x).strip()))


def _serialize_policy(p: Policy, versions: list[PolicyVersion]) -> dict:
    return {
        "policy_id": p.policy_id,
        "name": p.name,
        "description": p.description,
        "version": p.version,
        "condition_json": json.loads(p.condition_json or "{}"),
        "severity": p.severity,
        "outcome": p.outcome,
        "enabled": p.enabled,
        "department_scope": json.loads(p.department_scope or "[]"),
        "asset_scope": json.loads(p.asset_scope or "[]"),
        "endpoint_enforceable": bool(p.endpoint_enforceable),
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "updated_by": p.updated_by,
        "versions": [
            {
                "version": v.version,
                "name": v.name,
                "severity": v.severity,
                "outcome": v.outcome,
                "enabled": v.enabled,
                "department_scope": json.loads(getattr(v, "department_scope", "[]") or "[]"),
                "asset_scope": json.loads(getattr(v, "asset_scope", "[]") or "[]"),
                "endpoint_enforceable": bool(getattr(v, "endpoint_enforceable", False)),
                "changed_by": v.changed_by,
                "changed_at": v.changed_at.isoformat() if v.changed_at else None,
                "change_note": v.change_note,
                "condition_json": json.loads(v.condition_json or "{}"),
            }
            for v in sorted(versions, key=lambda x: x.version, reverse=True)
        ],
    }


@router.get("")
def list_policies(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    policies = db.query(Policy).order_by(Policy.policy_id.asc()).all()
    versions_map: dict[str, list[PolicyVersion]] = {}
    for v in db.query(PolicyVersion).all():
        versions_map.setdefault(v.policy_id, []).append(v)
    return {"policies": [_serialize_policy(p, versions_map.get(p.policy_id, [])) for p in policies]}


@router.post("")
def create_policy(
    req: PolicyCreateOrUpdateV2,
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    pid = req.policy_id or f"P-{db.query(Policy).count() + 1:03d}"
    if db.query(Policy).filter(Policy.policy_id == pid).first():
        raise HTTPException(status_code=409, detail=f"Policy {pid} already exists")

    cond_str = json.dumps(req.condition_json)
    dept_scope_list = _clean_scope_list(req.department_scope)
    asset_scope_list = _clean_scope_list(req.asset_scope)
    dept_scope_str = json.dumps(dept_scope_list)
    asset_scope_str = json.dumps(asset_scope_list)
    now = datetime.now(timezone.utc)
    pol = Policy(
        policy_id=pid,
        name=req.name,
        description=req.description,
        version=1,
        condition_json=cond_str,
        severity=req.severity,
        outcome=req.outcome,
        enabled=req.enabled,
        department_scope=dept_scope_str,
        asset_scope=asset_scope_str,
        endpoint_enforceable=req.endpoint_enforceable,
        updated_at=now,
        updated_by=current_user.username,
    )
    db.add(pol)
    db.add(
        PolicyVersion(
            policy_id=pid,
            version=1,
            name=req.name,
            description=req.description,
            condition_json=cond_str,
            severity=req.severity,
            outcome=req.outcome,
            enabled=req.enabled,
            department_scope=dept_scope_str,
            asset_scope=asset_scope_str,
            endpoint_enforceable=req.endpoint_enforceable,
            changed_by=current_user.username,
            changed_at=now,
            change_note=req.change_note or "Created policy",
        )
    )
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="policy",
        object_id=pid,
        after_obj={
            "version": 1,
            "name": req.name,
            "enabled": req.enabled,
            "outcome": req.outcome,
            "department_scope": dept_scope_list,
            "asset_scope": asset_scope_list,
        },
    )
    db.commit()
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    versions = db.query(PolicyVersion).filter(PolicyVersion.policy_id == pid).all()
    return {"policy": _serialize_policy(pol, versions), "decision_counts": counts}


@router.put("/{policy_id}")
def update_policy(
    policy_id: str,
    req: PolicyCreateOrUpdateV2,
    re_evaluate: bool = Query(default=True),
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer"])),
    db: Session = Depends(get_db),
):
    pol = db.query(Policy).filter(Policy.policy_id == policy_id).first()
    if not pol:
        raise HTTPException(status_code=404, detail=f"Policy {policy_id} not found")

    before = {
        "version": pol.version,
        "name": pol.name,
        "severity": pol.severity,
        "outcome": pol.outcome,
        "enabled": pol.enabled,
        "condition_json": json.loads(pol.condition_json or "{}"),
        "department_scope": json.loads(pol.department_scope or "[]"),
        "asset_scope": json.loads(pol.asset_scope or "[]"),
    }

    dept_scope_list = _clean_scope_list(req.department_scope)
    asset_scope_list = _clean_scope_list(req.asset_scope)
    dept_scope_str = json.dumps(dept_scope_list)
    asset_scope_str = json.dumps(asset_scope_list)

    pol.version += 1
    pol.name = req.name
    pol.description = req.description
    pol.condition_json = json.dumps(req.condition_json)
    pol.severity = req.severity
    pol.outcome = req.outcome
    pol.enabled = req.enabled
    pol.department_scope = dept_scope_str
    pol.asset_scope = asset_scope_str
    pol.endpoint_enforceable = req.endpoint_enforceable
    pol.updated_at = datetime.now(timezone.utc)
    pol.updated_by = current_user.username

    db.add(
        PolicyVersion(
            policy_id=pol.policy_id,
            version=pol.version,
            name=pol.name,
            description=pol.description,
            condition_json=pol.condition_json,
            severity=pol.severity,
            outcome=pol.outcome,
            enabled=pol.enabled,
            department_scope=dept_scope_str,
            asset_scope=asset_scope_str,
            endpoint_enforceable=pol.endpoint_enforceable,
            changed_by=current_user.username,
            changed_at=pol.updated_at,
            change_note=req.change_note or "Updated policy",
        )
    )
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="policy",
        object_id=pol.policy_id,
        before_obj=before,
        after_obj={
            "version": pol.version,
            "name": pol.name,
            "enabled": pol.enabled,
            "outcome": pol.outcome,
            "department_scope": dept_scope_list,
            "asset_scope": asset_scope_list,
        },
    )
    db.commit()

    counts = None
    if re_evaluate:
        counts = evaluate_all_activities(db)
        rebuild_lineage_edges(db)
        log_audit(
            db,
            who=current_user.username,
            role=current_user.role,
            what="decision",
            object_type="decision_engine",
            object_id=f"re-eval-{pol.policy_id}-v{pol.version}",
            after_obj=counts,
        )
        db.commit()

    versions = db.query(PolicyVersion).filter(PolicyVersion.policy_id == policy_id).all()
    return {"policy": _serialize_policy(pol, versions), "decision_counts": counts}


@router.post("/re-evaluate")
def re_evaluate_policies(
    current_user: UserAccount = Depends(require_roles(["admin", "reviewer", "analyst"])),
    db: Session = Depends(get_db),
):
    counts = evaluate_all_activities(db)
    rebuild_lineage_edges(db)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="decision",
        object_type="decision_engine",
        object_id="manual-re-evaluation",
        after_obj=counts,
    )
    db.commit()
    return {"status": "re-evaluated", "decision_counts": counts}
