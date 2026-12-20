from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Activity,
    Case,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Endpoint,
    UserAccount,
    Vendor,
)
from app.routers.endpoints_router import compute_effective_endpoint_status

router = APIRouter(prefix="/api/dashboard", tags=["Executive Dashboard"])


def compute_dashboard_summary(db: Session) -> dict:
    activities = db.query(Activity).all()
    decisions = {d.activity_id: d for d in db.query(Decision).all()}
    employees = {e.id: e for e in db.query(Employee).all()}
    departments = {d.id: d for d in db.query(Department).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    vendors = {v.vendor_id: v for v in db.query(Vendor).all()}
    cases = db.query(Case).all()

    by_state = Counter({"permitted": 0, "likely_violation": 0, "needs_review": 0, "insufficient_evidence": 0})
    by_category = Counter()
    by_dept_map: dict[str, dict] = {}
    for dept in departments.values():
        by_dept_map[dept.name] = {"department_id": dept.id, "department": dept.name, "total": 0, "permitted": 0, "likely_violation": 0, "needs_review": 0, "insufficient_evidence": 0}
    by_dept_map["Third-Party Vendor / External"] = {"department_id": "EXT", "department": "Third-Party Vendor / External", "total": 0, "permitted": 0, "likely_violation": 0, "needs_review": 0, "insufficient_evidence": 0}

    ext_dest_counts: dict[str, dict] = {}
    trend_map: dict[str, dict] = defaultdict(lambda: {"date": "", "permitted": 0, "likely_violation": 0, "needs_review": 0, "insufficient_evidence": 0})

    vendor_stats: dict[str, dict] = {
        v.vendor_id: {
            "vendor_id": v.vendor_id,
            "name": v.name,
            "contract_end": v.contract_end,
            "dsa_flag": v.dsa_flag,
            "events": 0,
            "violations": 0,
        }
        for v in vendors.values()
    }

    for act in activities:
        dec = decisions.get(act.activity_id)
        state = dec.state if dec else "insufficient_evidence"
        by_state[state] += 1

        # Classification category
        asset = assets.get(act.asset_id) if act.asset_id else None
        cls_name = asset.classification if asset else "Unknown"
        by_category[cls_name] += 1

        # Department
        emp = employees.get(act.actor_id) if act.actor_id else None
        if emp and emp.department_id in departments:
            dname = departments[emp.department_id].name
        else:
            dname = "Third-Party Vendor / External"
        by_dept_map[dname]["total"] += 1
        by_dept_map[dname][state] += 1

        # External destination exposure
        dest = destinations.get(act.destination) if act.destination else None
        if dest and dest.type != "internal":
            entry = ext_dest_counts.setdefault(
                dest.dest_id,
                {"dest_id": dest.dest_id, "name": dest.name, "type": dest.type, "approved": dest.approved, "total": 0, "violations": 0},
            )
            entry["total"] += 1
            if state == "likely_violation":
                entry["violations"] += 1

        # Trend by date
        day = act.timestamp[:10]
        trend_map[day]["date"] = day
        trend_map[day][state] += 1

        # Vendor stats
        if act.actor_id in vendor_stats:
            vendor_stats[act.actor_id]["events"] += 1
            if state == "likely_violation":
                vendor_stats[act.actor_id]["violations"] += 1
        elif dest and dest.type == "vendor":
            for v in vendors.values():
                if dest.dest_id in (v.approved_destinations or "") or dest.dest_id == f"DEST-{v.vendor_id}":
                    vendor_stats[v.vendor_id]["events"] += 1
                    if state == "likely_violation":
                        vendor_stats[v.vendor_id]["violations"] += 1

    open_cases = sum(1 for c in cases if c.status != "closed")
    closed_cases = sum(1 for c in cases if c.status == "closed")

    endpoints = db.query(Endpoint).all()
    ep_counts = {"total": len(endpoints), "active": 0, "offline": 0, "disabled": 0, "revoked": 0, "healthy_monitoring": 0}
    for ep in endpoints:
        eff = compute_effective_endpoint_status(ep)
        if eff in ep_counts:
            ep_counts[eff] += 1
        if eff == "active" and ep.monitoring_status == "healthy":
            ep_counts["healthy_monitoring"] += 1

    by_source = Counter(a.data_source or "seed_demo" for a in activities)

    return {
        "total_activities": len(activities),
        "real_telemetry_count": by_source.get("endpoint_telemetry", 0),
        "seed_demo_count": by_source.get("seed_demo", 0),
        "csv_import_count": by_source.get("csv_import", 0),
        "endpoint_stats": ep_counts,
        "by_state": dict(by_state),
        "by_category": [{"category": k, "count": v} for k, v in by_category.items()],
        "by_department": [v for v in by_dept_map.values() if v["total"] > 0],
        "external_destinations": sorted(ext_dest_counts.values(), key=lambda x: x["total"], reverse=True),
        "vendor_exposure": list(vendor_stats.values()),
        "open_cases": open_cases,
        "closed_cases": closed_cases,
        "total_cases": len(cases),
        "remediation_trend": [trend_map[k] for k in sorted(trend_map.keys())],
    }


@router.get("/summary")
def dashboard_summary(
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_dashboard_summary(db)
