from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Activity, Case, Decision, Endpoint, Organization, UserAccount
from app.reports import build_case_report, build_endpoint_report, build_executive_report
from app.routers.cases_router import serialize_case
from app.routers.dashboard_router import compute_dashboard_summary
from app.routers.endpoints_router import _serialize_endpoint
from app.seed_loader import log_audit

router = APIRouter(prefix="/api/reports", tags=["Reports & Exports"])


@router.get("/executive")
def export_executive_report(
    format: str = Query(default="pdf", pattern="^(pdf|docx|html)$"),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = compute_dashboard_summary(db)
    content, media_type, filename = build_executive_report(summary, format)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="report_generation",
        object_type="executive_report",
        object_id=filename,
        after_obj={"format": format, "total_activities": summary["total_activities"]},
    )
    db.commit()
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/endpoints")
def export_endpoints_report(
    format: str = Query(default="pdf", pattern="^(pdf|docx|html)$"),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orgs = {o.org_id: o.name for o in db.query(Organization).all()}
    eps = [_serialize_endpoint(ep, orgs.get(ep.org_id, "DARKMATTER Enterprise")) for ep in db.query(Endpoint).all()]
    content, media_type, filename = build_endpoint_report(eps, format)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="report_generation",
        object_type="endpoint_report",
        object_id=filename,
        after_obj={"format": format, "endpoint_count": len(eps)},
    )
    db.commit()
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/case/{case_id}")
def export_case_report(
    case_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|docx|html)$"),
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    dec = db.query(Decision).filter(Decision.decision_id == case.decision_id).first()
    act = db.query(Activity).filter(Activity.activity_id == case.activity_id).first()
    case_data = serialize_case(case, dec, act)

    content, media_type, filename = build_case_report(case_data, format)
    log_audit(
        db,
        who=current_user.username,
        role=current_user.role,
        what="report_generation",
        object_type="case_report",
        object_id=case_id,
        after_obj={"format": format, "filename": filename},
    )
    db.commit()
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
