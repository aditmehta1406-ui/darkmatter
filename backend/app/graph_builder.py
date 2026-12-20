"""Lineage & Risk Propagation Graph Builder.

Builds LineageEdge records strictly from recorded database rows:
- Activity transfers (actor -> asset, asset -> destination)
- VendorAccess grants (vendor -> workspace)
- AssetLocation presence (asset -> location)
- DataAsset ownership (owner -> asset)
Never invents inferred edges.
"""

import json
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    AssetLocation,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Endpoint,
    LineageEdge,
    Vendor,
    VendorAccess,
)


def rebuild_lineage_edges(db: Session) -> int:
    db.query(LineageEdge).delete()

    employees = {e.id: e for e in db.query(Employee).all()}
    vendors = {v.vendor_id: v for v in db.query(Vendor).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    decisions = {d.activity_id: d for d in db.query(Decision).all()}

    edges: list[LineageEdge] = []
    idx = 1

    def add_edge(from_node, from_type, to_node, to_type, relation, source_record_id, source_table, meta):
        nonlocal idx
        edges.append(
            LineageEdge(
                edge_id=f"EDGE-{idx:04d}",
                from_node=from_node,
                from_type=from_type,
                to_node=to_node,
                to_type=to_type,
                relation=relation,
                source_record_id=source_record_id,
                source_table=source_table,
                metadata_json=json.dumps(meta),
            )
        )
        idx += 1

    emp_evidence: dict[str, tuple[str, str]] = {}

    # 1. Ownership edges (strictly from DataAsset.owner_id, never invented)
    seen_dept_steward: set[tuple[str, str]] = set()
    for a in assets.values():
        if a.owner_id and a.owner_id in employees:
            emp_evidence.setdefault(a.owner_id, (a.asset_id, "data_assets"))
            add_edge(
                a.owner_id,
                "employee",
                a.asset_id,
                "asset",
                "ownership",
                a.asset_id,
                "data_assets",
                {"classification": a.classification, "role": "owner"},
            )
            dept_id = employees[a.owner_id].department_id
            if dept_id and (dept_id, a.asset_id) not in seen_dept_steward:
                seen_dept_steward.add((dept_id, a.asset_id))
                add_edge(
                    dept_id,
                    "department",
                    a.asset_id,
                    "asset",
                    "department_stewardship",
                    a.asset_id,
                    "data_assets",
                    {"owner_id": a.owner_id, "classification": a.classification},
                )
        if a.custodian_id and a.custodian_id in employees:
            emp_evidence.setdefault(a.custodian_id, (a.asset_id, "data_assets"))

    # 2. AssetLocation edges (duplicate exposure / storage presence)
    for loc in db.query(AssetLocation).all():
        add_edge(
            loc.asset_id,
            "asset",
            f"LOC:{loc.location_name}",
            "location",
            "asset_location",
            loc.source_record_id,
            "asset_locations",
            {"location_type": loc.location_type, "recorded_at": loc.recorded_at},
        )

    # 3. VendorAccess edges
    for g in db.query(VendorAccess).all():
        add_edge(
            g.vendor_id,
            "vendor",
            f"LOC:{g.asset_workspace}",
            "location",
            "vendor_access",
            g.grant_id,
            "vendor_access",
            {"granted_on": g.granted_on, "revoked_on": g.revoked_on},
        )

    # 4. Activity movement edges
    for act in db.query(Activity).all():
        dec = decisions.get(act.activity_id)
        state = dec.state if dec else "unknown"
        if act.actor_id and act.actor_id in employees:
            emp_evidence.setdefault(act.actor_id, (act.activity_id, "activities"))
            dept_id = employees[act.actor_id].department_id
            if dept_id and act.destination:
                add_edge(
                    dept_id,
                    "department",
                    act.destination,
                    "destination",
                    "department_activity",
                    act.activity_id,
                    "activities",
                    {"actor_id": act.actor_id, "action": act.action, "timestamp": act.timestamp, "decision_state": state},
                )
        if act.actor_id and act.asset_id:
            actor_type = "vendor" if act.actor_id in vendors else "employee"
            add_edge(
                act.actor_id,
                actor_type,
                act.asset_id,
                "asset",
                "activity",
                act.activity_id,
                "activities",
                {"action": act.action, "timestamp": act.timestamp, "decision_state": state, "bytes": act.bytes},
            )
        if act.asset_id and act.destination:
            add_edge(
                act.asset_id,
                "asset",
                act.destination,
                "destination",
                "activity",
                act.activity_id,
                "activities",
                {"action": act.action, "timestamp": act.timestamp, "decision_state": state, "bytes": act.bytes},
            )
        if act.endpoint_id:
            target_node = act.asset_id or act.destination
            target_type = "asset" if act.asset_id else "destination"
            if target_node:
                add_edge(
                    act.endpoint_id,
                    "endpoint",
                    target_node,
                    target_type,
                    "endpoint_activity",
                    act.activity_id,
                    "activities",
                    {"action": act.action, "timestamp": act.timestamp, "decision_state": state, "data_source": act.data_source},
                )

    # 5. Standalone Department membership edges (strictly backed by recorded activities or data_assets)
    for emp_id, (rec_id, rec_table) in sorted(emp_evidence.items()):
        emp = employees.get(emp_id)
        if emp and emp.department_id:
            add_edge(
                emp.id,
                "employee",
                emp.department_id,
                "department",
                "department_membership",
                rec_id,
                rec_table,
                {"department_id": emp.department_id, "role_id": emp.role_id},
            )

    db.add_all(edges)
    db.commit()
    return len(edges)


def build_graph_payload(db: Session, filter_state: str | None = None, filter_asset_id: str | None = None) -> dict:
    employees = {e.id: e for e in db.query(Employee).all()}
    departments = {d.id: d for d in db.query(Department).all()}
    vendors = {v.vendor_id: v for v in db.query(Vendor).all()}
    assets = {a.asset_id: a for a in db.query(DataAsset).all()}
    destinations = {d.dest_id: d for d in db.query(Destination).all()}
    endpoints = {ep.endpoint_id: ep for ep in db.query(Endpoint).all()}

    edges_q = db.query(LineageEdge).all()
    filtered_edges = []
    for e in edges_q:
        meta = json.loads(e.metadata_json or "{}")
        if filter_state and e.relation in ("activity", "department_activity") and meta.get("decision_state") != filter_state:
            continue
        if filter_asset_id and filter_asset_id not in (e.from_node, e.to_node):
            continue
        filtered_edges.append((e, meta))

    nodes_map: dict[str, dict] = {}

    def ensure_node(node_id: str, node_type: str):
        if node_id in nodes_map:
            return
        label = node_id
        risk = "normal"
        dept_name = None
        extra: dict = {}
        if node_type == "employee" and node_id in employees:
            emp = employees[node_id]
            label = f"{emp.name}\n({emp.id})"
            dept_name = departments[emp.department_id].name if emp.department_id in departments else emp.department_id
            extra = {"department": dept_name, "department_id": emp.department_id, "role_id": emp.role_id}
        elif node_type == "department" and node_id in departments:
            d = departments[node_id]
            emp_count = sum(1 for emp in employees.values() if emp.department_id == d.id)
            label = f"{d.name}\n({d.id})"
            risk = d.risk_tier if d.risk_tier in ("high", "medium") else "normal"
            extra = {"department_id": d.id, "name": d.name, "risk_tier": d.risk_tier, "employee_count": emp_count}
        elif node_type == "vendor" and node_id in vendors:
            v = vendors[node_id]
            label = f"{v.name}\n({v.vendor_id})"
            extra = {"contract_end": v.contract_end, "dsa_flag": v.dsa_flag}
        elif node_type == "asset" and node_id in assets:
            a = assets[node_id]
            label = f"{a.name}\n({a.classification})"
            risk = "high" if a.classification == "Restricted" else ("medium" if a.classification == "Confidential" else "normal")
            extra = {"classification": a.classification, "sha256_hash": a.sha256_hash, "owner_id": a.owner_id or "Unresolved"}
        elif node_type == "destination" and node_id in destinations:
            d = destinations[node_id]
            label = f"{d.name}\n({d.type})"
            risk = "critical" if not d.approved else "normal"
            extra = {"type": d.type, "approved": d.approved, "category": d.category}
        elif node_type == "location":
            label = node_id.replace("LOC:", "")
        elif node_type == "endpoint" and node_id in endpoints:
            ep = endpoints[node_id]
            label = f"{ep.device_name}\n({ep.endpoint_id})"
            risk = "critical" if ep.status == "revoked" else ("medium" if ep.status != "active" else "normal")
            extra = {"status": ep.status, "os_version": ep.os_version, "enrolled_user": ep.enrolled_user}

        nodes_map[node_id] = {
            "id": node_id,
            "label": label,
            "type": node_type,
            "risk": risk,
            "extra": extra,
        }

    edge_list = []
    for e, meta in filtered_edges:
        ensure_node(e.from_node, e.from_type)
        ensure_node(e.to_node, e.to_type)
        edge_list.append(
            {
                "id": e.edge_id,
                "source": e.from_node,
                "target": e.to_node,
                "relation": e.relation,
                "source_record_id": e.source_record_id,
                "source_table": e.source_table,
                "metadata": meta,
            }
        )

    # Duplicate hash propagation summary (strictly from AssetLocation + DataAsset)
    loc_counts: dict[str, list[str]] = {}
    for loc in db.query(AssetLocation).all():
        loc_counts.setdefault(loc.asset_id, []).append(loc.location_name)
    duplicate_clusters = []
    for aid, locs in loc_counts.items():
        uniq = sorted(set(locs))
        if len(uniq) > 2 and aid in assets:
            a = assets[aid]
            owner_name = employees[a.owner_id].name if a.owner_id and a.owner_id in employees else "Unresolved"
            duplicate_clusters.append(
                {
                    "asset_id": aid,
                    "asset_name": a.name,
                    "classification": a.classification,
                    "sha256_hash": a.sha256_hash,
                    "owner": owner_name,
                    "location_count": len(uniq),
                    "locations": uniq,
                }
            )

    return {
        "nodes": list(nodes_map.values()),
        "edges": edge_list,
        "duplicate_clusters": duplicate_clusters,
    }
