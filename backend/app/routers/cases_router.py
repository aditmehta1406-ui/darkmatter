import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.models import Activity, Case, CaseNote, Decision, UserAccount
from app.schemas import CaseCreateRequest, CaseNoteCreate, CaseUpdateRequest, ReviewerOverrideRequest
from app.seed_loader import log_audit

router = APIRouter(prefix="/api/cases", tags=["Governance Case Management"])

VALID_STATES = {"permitted", "likely_violation", "needs_review", "insufficient_evidence"}
VALID_STATUSES = {"open", "in_triage", "pending_approval", "closed"}


def serialize_case(c: Case, dec: Decision | None, act: Activity | None) -> dict:
    return {
        "case_id": c.case_id,
        "activity_id": c.activity_id,
        "decision_id": c.decision_id,
        "title": c.title,
        "status": c.status,
        "priority": c.priority,
        "assignee": c.assignee,
        "evidence_refs": json.loads(c.evidence_refs or "[]"),
        "approvals": json.loads(c.approvals or "[]"),
        "corrective_actions": json.loads(c.corrective_actions or "[]"),
        "closure_reason": c.closure_reason,
        "decision_state": dec.state if dec else "insufficient_evidence",
        "policy_id": dec.policy_id if dec else None,
        "policy_version": dec.policy_version if dec else None,
        "ownership_display": dec.ownership_display if dec else "Unresolved",
        "six_questions": json.loads(dec.six_questions) if dec else {},
        "reviewer_override_state": c.reviewer_override_state,
        "reviewer_override_reason": c.reviewer_override_reason,
        "reviewer_override_by": c.reviewer_override_by,
        "reviewer_override_at": c.reviewer_override_at.isoformat() if c.reviewer_override_at else None,
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "closed_at": c.closed_at.isoformat() if c.closed_at else None,
        "activity_timestamp": act.timestamp if act else None,
        "notes": [
            {
                "id": n.id,
                "author": n.author,
                "note_text": n.note_text,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in sorted(c.notes, key=lambda x: x.id)
        ],
    }


@router.get("")
def list_cases(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cases = db.query(Case).order_by(Case.created_at.desc()).all()
    decisions = {d.decision_id: d for d in db.query(Decision).all()}
    activities = {a.activity_id: a for a in db.query(Activity).all()}
    return {"cases": [serialize_case(c, decisions.get(c.decision_id), activities.get(c.activity_id)) for c in cases]}


@router.post("")
def create_case(
    req: CaseCreateRequest,
    current_user: UserAccount = Depends(require_roles(["analyst", "reviewer", "admin"])),
    db: Session = Depends(get_db),
):
    act = db.query(Activity).filter(Activity.activity_id == req.activity_id).first()
    if not act:
        raise HTTPException(status_code=404, detail=f"Activity {req.activity_id} not found")
    dec = db.query(Decision).filter(Decision.activity_id == req.activity_id).first()
    if not dec:
        raise HTTPException(status_code=404, detail=f"Decision for {req.activity_id} not found")

    existing = db.query(Case).filter(Case.activity_id == req.activity_id).first()
    if existing:
        return serialize_case(existing, dec, act)

    cid = f"CASE-{uuid.uuid4().hex[:6].upper()}"
    title = req.title or f"[{dec.state.upper()}] {act.activity_id} — {act.action} {act.asset_id or 'Unknown'}"
    evidence = json.loads(dec.evidence_ids or "[]")
    case = Case(
        case_id=cid,
        activity_id=act.activity_id,
        decision_id=dec.decision_id,
        title=title,
        status="open",
        priority=req.priority,
        assignee=req.assignee or current_user.username,
        evidence_refs=json.dumps(evidence),
        approvals="[]",
        corrective_actions=json.dumps([dec.recommended_action] if dec.recommended_action else []),
        created_by=current_user.username,
    )
    db.add(case)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="case_create",
        object_type="case",
        object_id=cid,
        after_obj={"activity_id": act.activity_id, "decision_state": dec.state, "assignee": case.assignee},
    )
    db.commit()
    db.refresh(case)
    return serialize_case(case, dec, act)


@router.patch("/{case_id}")
def update_case(
    case_id: str,
    req: CaseUpdateRequest,
    current_user: UserAccount = Depends(require_roles(["analyst", "reviewer", "admin"])),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    before = {"status": case.status, "assignee": case.assignee, "priority": case.priority, "closure_reason": case.closure_reason}

    if req.status is not None:
        if req.status not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid status '{req.status}'")
        if req.status == "closed":
            if current_user.role not in ("reviewer", "admin", "analyst"):
                raise HTTPException(status_code=403, detail="Not authorized to close cases")
            reason = (req.closure_reason if req.closure_reason is not None else case.closure_reason) or ""
            if not reason.strip():
                raise HTTPException(status_code=400, detail="Mandatory closure_reason is required when closing a case")
            case.closure_reason = reason.strip()
            case.closed_at = datetime.now(timezone.utc)
        case.status = req.status
    elif req.closure_reason is not None:
        case.closure_reason = req.closure_reason

    if req.priority is not None:
        case.priority = req.priority
    if req.assignee is not None:
        case.assignee = req.assignee
    if req.evidence_refs is not None:
        case.evidence_refs = json.dumps(req.evidence_refs)
    if req.approvals is not None:
        case.approvals = json.dumps(req.approvals)
    if req.corrective_actions is not None:
        case.corrective_actions = json.dumps(req.corrective_actions)

    case.updated_at = datetime.now(timezone.utc)

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="approval" if req.approvals is not None else "case_update",
        object_type="case",
        object_id=case_id,
        before_obj=before,
        after_obj={"status": case.status, "assignee": case.assignee, "priority": case.priority, "closure_reason": case.closure_reason},
    )
    db.commit()
    db.refresh(case)
    dec = db.query(Decision).filter(Decision.decision_id == case.decision_id).first()
    act = db.query(Activity).filter(Activity.activity_id == case.activity_id).first()
    return serialize_case(case, dec, act)


@router.post("/{case_id}/notes")
def add_case_note(
    case_id: str,
    req: CaseNoteCreate,
    current_user: UserAccount = Depends(require_roles(["analyst", "reviewer", "admin"])),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    if not req.note_text.strip():
        raise HTTPException(status_code=400, detail="Note text cannot be empty")
    note = CaseNote(case_id=case_id, author=current_user.username, note_text=req.note_text.strip())
    db.add(note)
    case.updated_at = datetime.now(timezone.utc)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="edit",
        object_type="case_note",
        object_id=case_id,
        after_obj={"note_text": note.note_text},
    )
    db.commit()
    db.refresh(case)
    dec = db.query(Decision).filter(Decision.decision_id == case.decision_id).first()
    act = db.query(Activity).filter(Activity.activity_id == case.activity_id).first()
    return serialize_case(case, dec, act)


@router.post("/{case_id}/override")
def reviewer_override(
    case_id: str,
    req: ReviewerOverrideRequest,
    current_user: UserAccount = Depends(require_roles(["reviewer", "admin"])),
    db: Session = Depends(get_db),
):
    """Store reviewer override on Case WITHOUT deleting or altering the original Decision."""
    if req.override_state not in VALID_STATES:
        raise HTTPException(status_code=400, detail=f"Invalid override_state '{req.override_state}'")
    if not req.reason.strip():
        raise HTTPException(status_code=400, detail="Override reason is mandatory")

    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    dec = db.query(Decision).filter(Decision.decision_id == case.decision_id).first()
    before = {"original_decision_state": dec.state if dec else None, "reviewer_override_state": case.reviewer_override_state}

    case.reviewer_override_state = req.override_state
    case.reviewer_override_reason = req.reason.strip()
    case.reviewer_override_by = current_user.username
    case.reviewer_override_at = datetime.now(timezone.utc)
    case.updated_at = datetime.now(timezone.utc)

    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="override",
        object_type="case",
        object_id=case_id,
        before_obj=before,
        after_obj={
            "original_decision_state_preserved": dec.state if dec else None,
            "reviewer_override_state": case.reviewer_override_state,
            "reason": case.reviewer_override_reason,
        },
    )
    db.commit()
    db.refresh(case)
    act = db.query(Activity).filter(Activity.activity_id == case.activity_id).first()
    return serialize_case(case, dec, act)
