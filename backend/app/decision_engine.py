"""Pure-Python + DB-driven Decision Engine & Six-Question Investigation Builder.

Implements Project DARKMATTER decision precedence (never hard-coded):
1. Required fields missing (or unresolved ownership P-008) -> insufficient_evidence
2. Valid, in-scope, unexpired approval/exception or Public data (P-009) -> permitted
3. Enabled violating rule matches and no valid exception -> likely_violation
4. Unusual or reviewable context partly explains it -> needs_review
5. Otherwise -> permitted
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    Activity,
    Approval,
    AssetLocation,
    DataAsset,
    Decision,
    Department,
    Destination,
    Employee,
    Policy,
    Role,
    Vendor,
    VendorAccess,
)


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _date_part(ts: str) -> str:
    return ts[:10]


def _vendor_active_on(
    vendor: Vendor,
    act_date: str,
    approvals_by_id: dict[str, Approval] | None = None,
) -> tuple[bool, str | None]:
    """Return (is_active, extension_approval_id)."""
    if vendor.contract_start <= act_date <= vendor.contract_end:
        return True, None
    if vendor.extension_record:
        try:
            ext = json.loads(vendor.extension_record)
            ext_until = ext.get("extended_until", "")
            appr_id = ext.get("approval_id")
            if ext_until and act_date <= ext_until:
                if appr_id and approvals_by_id and appr_id in approvals_by_id:
                    appr = approvals_by_id[appr_id]
                    if (appr.status or "active") != "active":
                        return False, None
                    if act_date < _date_part(appr.valid_from) or act_date > _date_part(appr.valid_to):
                        return False, None
                return True, appr_id
        except (ValueError, TypeError):
            pass
    return False, None


def _approval_matches_scope(
    approval: Approval,
    activity: Activity,
    actor_emp: Employee | None,
    asset: DataAsset | None,
    vendor: Vendor | None,
) -> tuple[bool, str | None]:
    """Verify status, temporal validity, and scope constraints for an approval record."""
    appr_status = (getattr(approval, "status", None) or "active").lower()
    if appr_status == "revoked":
        return False, f"Approval {approval.approval_id} has been revoked and is treated as invalid"

    act_ts = _parse_iso(activity.timestamp)
    vf = _parse_iso(approval.valid_from)
    vt = _parse_iso(approval.valid_to)

    if appr_status == "expired" or act_ts > vt:
        return False, f"Approval {approval.approval_id} expired on {approval.valid_to} (treated as no approval per P-007)"
    if act_ts < vf:
        return False, f"Approval {approval.approval_id} not yet valid at {activity.timestamp} (starts {approval.valid_from})"

    try:
        scope = json.loads(approval.scope)
    except (ValueError, TypeError):
        return False, f"Approval {approval.approval_id} has malformed scope metadata"

    if not isinstance(scope, dict) or not scope:
        return False, f"Approval {approval.approval_id} has empty/unspecified scope and requires manual verification"

    if "employee_id" in scope and (activity.actor_id or "") != scope["employee_id"]:
        return False, f"Approval {approval.approval_id} scoped to employee {scope['employee_id']}, actor was {activity.actor_id}"
    if "activity_id" in scope and activity.activity_id != scope["activity_id"]:
        return False, f"Approval {approval.approval_id} scoped to activity {scope['activity_id']}"
    if "asset_id" in scope and activity.asset_id != scope["asset_id"]:
        return False, f"Approval {approval.approval_id} scoped to asset {scope['asset_id']}, activity used {activity.asset_id}"
    if "department_id" in scope and actor_emp and actor_emp.department_id != scope["department_id"]:
        return False, f"Approval {approval.approval_id} scoped to department {scope['department_id']}, actor is in {actor_emp.department_id}"
    if "role_id" in scope and actor_emp and actor_emp.role_id != scope["role_id"]:
        return False, f"Approval {approval.approval_id} scoped to role {scope['role_id']}, actor has {actor_emp.role_id}"
    if "destination" in scope and activity.destination != scope["destination"]:
        return False, f"Approval {approval.approval_id} scoped to destination {scope['destination']}, activity targeted {activity.destination}"
    if "actions" in scope and activity.action not in scope["actions"]:
        return False, f"Approval {approval.approval_id} scoped to actions {scope['actions']}, activity was '{activity.action}'"
    if "classifications" in scope and asset and asset.classification not in scope["classifications"]:
        return False, f"Approval {approval.approval_id} scoped to {scope['classifications']}, asset is {asset.classification}"
    if "vendor_id" in scope and vendor and vendor.vendor_id != scope["vendor_id"]:
        return False, f"Approval {approval.approval_id} scoped to vendor {scope['vendor_id']}"

    return True, None


def _policy_matches_scope(
    policy: Policy,
    actor_emp: Employee | None,
    asset: DataAsset | None,
) -> tuple[bool, str]:
    """Evaluate department_scope and asset_scope.

    Empty list [] means unrestricted (matches all departments or all assets).
    Non-empty lists require an exact match; both non-empty scopes must match (logical AND).
    """
    try:
        dept_scope = json.loads(getattr(policy, "department_scope", "[]") or "[]")
        if not isinstance(dept_scope, list):
            dept_scope = []
    except (ValueError, TypeError):
        dept_scope = []

    try:
        asset_scope = json.loads(getattr(policy, "asset_scope", "[]") or "[]")
        if not isinstance(asset_scope, list):
            asset_scope = []
    except (ValueError, TypeError):
        asset_scope = []

    if dept_scope:
        if actor_emp is None or actor_emp.department_id not in dept_scope:
            actor_dept = actor_emp.department_id if actor_emp else "none/non-employee"
            return False, f"{policy.policy_id} skipped: department '{actor_dept}' not in department_scope {dept_scope}"

    if asset_scope:
        if asset is None or (asset.asset_id not in asset_scope and asset.classification not in asset_scope):
            asset_desc = f"{asset.asset_id}/{asset.classification}" if asset else "missing"
            return False, f"{policy.policy_id} skipped: asset '{asset_desc}' not in asset_scope {asset_scope}"

    if not dept_scope and not asset_scope:
        return True, "global scope (all departments, all assets)"
    dept_label = dept_scope if dept_scope else ["ALL"]
    asset_label = asset_scope if asset_scope else ["ALL"]
    return True, f"matched scope (departments={dept_label}, assets={asset_label})"


def _resolve_ownership(asset: DataAsset | None, employees_by_id: dict[str, Employee]) -> tuple[str, str, list[str]]:
    """Apply P-008: Never invent an owner. Return (status, display, uncertainties)."""
    if asset is None:
        return "unresolved_missing", "Unresolved (Asset record not found in catalog)", ["Asset missing from DataAsset catalog; owner cannot be determined"]

    try:
        conflicts = json.loads(asset.conflicting_owner_ids or "[]")
    except (ValueError, TypeError):
        conflicts = []

    if len(set(conflicts)) >= 2:
        names = [
            f"{employees_by_id[eid].name} ({eid})" if eid in employees_by_id else eid
            for eid in conflicts
        ]
        return (
            "unresolved_conflicting",
            f"Unresolved (Conflicting owners: {' vs '.join(names)})",
            [f"Conflicting owner records on {asset.asset_id}: {', '.join(conflicts)}"],
        )

    if not asset.owner_id:
        cust = (
            f"{employees_by_id[asset.custodian_id].name} ({asset.custodian_id})"
            if asset.custodian_id and asset.custodian_id in employees_by_id
            else "None"
        )
        return (
            "unresolved_missing",
            f"Unresolved (Missing owner; Custodian: {cust})",
            [f"Asset {asset.asset_id} has no assigned owner in data catalog"],
        )

    owner_emp = employees_by_id.get(asset.owner_id)
    cust_emp = employees_by_id.get(asset.custodian_id) if asset.custodian_id else None
    owner_str = f"{owner_emp.name} ({asset.owner_id})" if owner_emp else asset.owner_id
    cust_str = f"{cust_emp.name} ({asset.custodian_id})" if cust_emp else (asset.custodian_id or "None")
    return "resolved", f"Owner: {owner_str} | Custodian: {cust_str}", []


def _match_generic_condition(
    cond: dict[str, Any],
    activity: Activity,
    asset: DataAsset | None,
    dest: Destination | None,
) -> bool:
    """Evaluate custom/edited JSON policy conditions dynamically."""
    if not asset or not dest:
        return False
    if "classifications" in cond and asset.classification not in cond["classifications"]:
        return False
    if "actions" in cond and activity.action not in cond["actions"]:
        return False
    if "destination_type" in cond and dest.type != cond["destination_type"]:
        return False
    if "destination_approved" in cond and bool(dest.approved) != bool(cond["destination_approved"]):
        return False
    if "min_bytes" in cond and (activity.bytes or 0) < int(cond["min_bytes"]):
        return False
    return True


def evaluate_activity(
    activity: Activity,
    policies: list[Policy],
    employees_by_id: dict[str, Employee],
    departments_by_id: dict[str, Department],
    roles_by_id: dict[str, Role],
    assets_by_id: dict[str, DataAsset],
    hash_locations_map: dict[str, list[AssetLocation]],
    vendors_by_id: dict[str, Vendor],
    vendor_grants_by_vendor: dict[str, list[VendorAccess]],
    destinations_by_id: dict[str, Destination],
    approvals_by_id: dict[str, Approval],
) -> dict[str, Any]:
    """Compute a complete, defensible Decision dict for a single Activity."""
    policies_by_id = {p.policy_id: p for p in policies if p.enabled}

    actor_emp = employees_by_id.get(activity.actor_id) if activity.actor_id else None
    actor_vendor = vendors_by_id.get(activity.actor_id) if activity.actor_id else None
    asset = assets_by_id.get(activity.asset_id) if activity.asset_id else None
    dest = destinations_by_id.get(activity.destination) if activity.destination else None
    role = roles_by_id.get(actor_emp.role_id) if actor_emp else None
    dept = departments_by_id.get(actor_emp.department_id) if actor_emp else None

    # Resolve vendor if either actor is a vendor OR destination belongs to a vendor
    dest_vendor: Vendor | None = None
    if dest and dest.type == "vendor":
        for v in vendors_by_id.values():
            approved_dests = json.loads(v.approved_destinations or "[]")
            if dest.dest_id in approved_dests or dest.dest_id == f"DEST-{v.vendor_id}":
                dest_vendor = v
                break
    vendor = actor_vendor or dest_vendor

    ownership_status, ownership_display, ownership_uncertainties = _resolve_ownership(asset, employees_by_id)
    uncertainties: list[str] = list(ownership_uncertainties)
    scope_notes: list[str] = []
    evidence_ids: list[str] = [activity.activity_id]
    if asset:
        evidence_ids.append(asset.asset_id)
    if actor_emp:
        evidence_ids.append(actor_emp.id)
    if vendor:
        evidence_ids.append(vendor.vendor_id)
    if dest:
        evidence_ids.append(dest.dest_id)

    hash_locs = hash_locations_map.get(asset.sha256_hash, []) if asset else []
    distinct_loc_names = sorted({loc.location_name for loc in hash_locs})
    for loc in hash_locs:
        evidence_ids.append(loc.source_record_id)

    # Check approval record
    approval: Approval | None = approvals_by_id.get(activity.approval_ref) if activity.approval_ref else None
    valid_approval: Approval | None = None
    approval_expired = False

    if activity.approval_ref:
        if approval is None:
            uncertainties.append(f"Referenced approval_ref '{activity.approval_ref}' does not exist in approvals register")
        else:
            evidence_ids.append(approval.approval_id)
            try:
                appr_refs = json.loads(getattr(approval, "evidence_refs", "[]") or "[]")
                if isinstance(appr_refs, list):
                    evidence_ids.extend(str(r) for r in appr_refs if r)
            except (ValueError, TypeError):
                pass
            p7_enabled = "P-007" in policies_by_id
            ok, msg = _approval_matches_scope(approval, activity, actor_emp, asset, vendor)
            if ok:
                valid_approval = approval
            else:
                if msg and "expired" in msg.lower():
                    approval_expired = True
                if p7_enabled or not approval_expired:
                    uncertainties.append(msg or f"Approval {approval.approval_id} out of scope")
                else:
                    valid_approval = approval

    if activity.bytes is None:
        uncertainties.append("Byte volume missing or non-numeric in source telemetry")
    if not activity.business_purpose:
        uncertainties.append("No business_purpose provided by actor")

    def check_scope(pol: Policy) -> tuple[bool, str]:
        matched, desc = _policy_matches_scope(pol, actor_emp, asset)
        if not matched:
            scope_notes.append(desc)
        return matched, desc

    # Helper to package the final decision + 6-question investigation framework
    def finalize(
        state: str,
        matched_policy: Policy | None,
        matched_condition: str,
        recommended_action: str,
        extra_uncertainties: list[str] | None = None,
    ) -> dict[str, Any]:
        all_uncertainties = list(dict.fromkeys(uncertainties + (extra_uncertainties or [])))
        actor_label = (
            f"{actor_emp.name} ({actor_emp.id}, {role.name if role else 'Unknown role'}, {dept.name if dept else 'Unknown dept'})"
            if actor_emp
            else (f"{actor_vendor.name} ({actor_vendor.vendor_id}, Vendor Account)" if actor_vendor else (activity.actor_id or "Unknown/Missing Actor"))
        )
        asset_label = f"{asset.name} ({asset.asset_id}, {asset.classification})" if asset else (activity.asset_id or "Unknown/Missing Asset")
        dest_label = f"{dest.name} ({dest.dest_id}, {dest.type}, approved={'Yes' if dest.approved else 'No'})" if dest else (activity.destination or "Unknown/Missing Destination")
        size_mb = round((activity.bytes or 0) / 1_000_000, 2)

        what_happened = (
            f"On {activity.timestamp}, {actor_label} performed '{activity.action or 'unknown'}' "
            f"on {asset_label} ({size_mb} MB) from '{activity.source or 'unknown'}' "
            f"to {dest_label}. Stated purpose: {activity.business_purpose or 'None provided'}."
        )
        policy_id = matched_policy.policy_id if matched_policy else None
        policy_version = matched_policy.version if matched_policy else None
        policy_text = (
            f"{matched_policy.policy_id} v{matched_policy.version} ({matched_policy.name}): {matched_condition}"
            if matched_policy
            else f"Precedence evaluation: {matched_condition}"
        )
        if valid_approval:
            policy_text += f" | Valid exception: {valid_approval.approval_id} ({valid_approval.reason})"
        elif approval_expired and approval:
            policy_text += f" | Expired approval {approval.approval_id} invalidated by P-007"

        six_questions = {
            "what_happened": what_happened,
            "which_policy_applies": policy_text,
            "who_owns_the_data": ownership_display,
            "what_evidence_supports_it": {
                "event_id": activity.activity_id,
                "actor": actor_label,
                "timestamp_normalized": activity.timestamp,
                "timestamp_raw": activity.timestamp_raw,
                "asset": asset_label,
                "destination": dest_label,
                "policy_id": policy_id or "Precedence-Rule",
                "policy_version": policy_version,
                "scope_evaluation": scope_notes,
                "approval_record": valid_approval.approval_id if valid_approval else (f"{approval.approval_id} (INVALID/EXPIRED)" if approval else "None found"),
                "evidence_ids": list(dict.fromkeys(evidence_ids)),
                "duplicate_locations": distinct_loc_names if len(distinct_loc_names) > 1 else [],
            },
            "what_remains_uncertain": all_uncertainties if all_uncertainties else ["No material telemetry gaps or conflicts identified."],
            "what_action_is_required": recommended_action,
        }

        return {
            "activity_id": activity.activity_id,
            "state": state,
            "policy_id": policy_id,
            "policy_version": policy_version,
            "matched_condition": matched_condition,
            "evidence_ids": list(dict.fromkeys(evidence_ids)),
            "uncertainty": all_uncertainties,
            "recommended_action": recommended_action,
            "ownership_status": ownership_status,
            "ownership_display": ownership_display,
            "six_questions": six_questions,
        }

    # =========================================================================
    # PRECEDENCE 1: Required fields / catalog entities missing -> insufficient_evidence
    # =========================================================================
    missing_fields = []
    if not activity.timestamp:
        missing_fields.append("timestamp")
    if not activity.actor_id or (actor_emp is None and actor_vendor is None):
        missing_fields.append("actor_id")
    if not activity.action:
        missing_fields.append("action")
    if not activity.asset_id or asset is None:
        missing_fields.append("asset_id")
    if not activity.destination or dest is None:
        missing_fields.append("destination")

    if missing_fields:
        return finalize(
            "insufficient_evidence",
            None,
            f"Required telemetry or catalog fields missing/unresolvable: {', '.join(missing_fields)}",
            "Investigate telemetry pipeline gaps, verify destination/asset registry, and re-ingest complete event before closing.",
            [f"Missing or uncatalogued required fields: {', '.join(missing_fields)}"],
        )

    if activity.approval_ref and approval is None:
        return finalize(
            "insufficient_evidence",
            None,
            f"Referenced approval '{activity.approval_ref}' could not be verified in approvals register",
            "Request valid approval record from actor or manager before permitting activity.",
        )

    if "P-008" in policies_by_id and ownership_status != "resolved":
        p8 = policies_by_id["P-008"]
        ok_scope, scope_desc = check_scope(p8)
        if ok_scope:
            scope_notes.append(f"P-008 {scope_desc}")
            return finalize(
                "insufficient_evidence",
                p8,
                f"Asset ownership is {ownership_display} [{scope_desc}]",
                "Assign or reconcile authoritative data owner in Data Catalog (do not infer owner); notify custodian.",
            )

    # =========================================================================
    # PRECEDENCE 2: Valid, in-scope, unexpired approval OR P-009 Public data -> permitted
    # =========================================================================
    # Check duplicate hash locations first? Note: if valid_approval is present AND not duplicate sprawl, permitted.
    # For vendor activities, confirm vendor contract/extension is valid too if approval is present.
    if valid_approval is not None:
        return finalize(
            "permitted",
            None,
            f"Valid, in-scope, unexpired approval {valid_approval.approval_id} verified ({valid_approval.reason})",
            "No enforcement action required; retain approval evidence for audit trail.",
        )

    if "P-009" in policies_by_id and asset.classification == "Public":
        p9 = policies_by_id["P-009"]
        ok_scope, scope_desc = check_scope(p9)
        if ok_scope:
            scope_notes.append(f"P-009 {scope_desc}")
            return finalize(
                p9.outcome,
                p9,
                f"Asset classification is Public; external or internal distribution permitted under P-009 [{scope_desc}]",
                "No action required; retain telemetry record.",
            )

    # =========================================================================
    # PRECEDENCE 3: Enabled violating rule matches and no valid exception -> likely_violation
    # =========================================================================
    act_date = _date_part(activity.timestamp)

    # P-001: Restricted/Confidential uploaded, prompted, or shared to unapproved AI service
    if "P-001" in policies_by_id:
        p1 = policies_by_id["P-001"]
        cond = json.loads(p1.condition_json)
        if _match_generic_condition(cond, activity, asset, dest):
            ok_scope, scope_desc = check_scope(p1)
            if ok_scope:
                scope_notes.append(f"P-001 {scope_desc}")
                verb = "prompted/submitted" if activity.action == "prompt" else f"transferred via '{activity.action}'"
                return finalize(
                    p1.outcome,
                    p1,
                    f"{asset.classification} asset {verb} to unapproved external AI service '{dest.name}' [{scope_desc}]",
                    "Open high-priority DLP case, restrict external AI access, notify data owner, and verify prompt/payload purge.",
                )

    # P-003: Vendor access after contract end without extension or revocation proof
    if "P-003" in policies_by_id and vendor is not None:
        p3 = policies_by_id["P-003"]
        active, _ = _vendor_active_on(vendor, act_date, approvals_by_id)
        if not active:
            ok_scope, scope_desc = check_scope(p3)
            if ok_scope:
                scope_notes.append(f"P-003 {scope_desc}")
                grants = vendor_grants_by_vendor.get(vendor.vendor_id, [])
                unrevoked = [g.grant_id for g in grants if not g.revoked_on]
                evidence_ids.extend(unrevoked)
                return finalize(
                    p3.outcome,
                    p3,
                    f"Vendor {vendor.name} ({vendor.vendor_id}) contract ended {vendor.contract_end}; activity occurred on {act_date} with no active extension and unrevoked grants {unrevoked} [{scope_desc}]",
                    "Revoke stale vendor access immediately, open third-party lifecycle incident case, and confirm contract termination or extension.",
                    [f"Stale unrevoked vendor grants: {', '.join(unrevoked)}"] if unrevoked else [],
                )

    # P-002: Vendor sharing requires valid contract + DSA + approved destination
    if "P-002" in policies_by_id and vendor is not None:
        p2 = policies_by_id["P-002"]
        active, _ = _vendor_active_on(vendor, act_date, approvals_by_id)
        approved_dests = json.loads(vendor.approved_destinations or "[]")
        missing_reqs = []
        if not active:
            missing_reqs.append(f"expired contract ({vendor.contract_end})")
        if not vendor.dsa_flag:
            missing_reqs.append("missing signed Data-Sharing Agreement (dsa_flag=False)")
        if not dest.approved or dest.dest_id not in approved_dests:
            missing_reqs.append(f"unapproved vendor destination ({dest.dest_id})")
        if missing_reqs:
            ok_scope, scope_desc = check_scope(p2)
            if ok_scope:
                scope_notes.append(f"P-002 {scope_desc}")
                return finalize(
                    p2.outcome,
                    p2,
                    f"Vendor sharing control failed for {vendor.name}: {', '.join(missing_reqs)} [{scope_desc}]",
                    "Suspend sharing to vendor workspace, obtain signed DSA / contract verification, and notify Legal & data owner.",
                )

    # P-005: External unapproved sharing of Restricted/Confidential data (non-AI) without approval
    if "P-005" in policies_by_id:
        p5 = policies_by_id["P-005"]
        cond = json.loads(p5.condition_json)
        excl_types = cond.get("exclude_destination_types", [])
        if (
            asset.classification in cond.get("classifications", ["Restricted", "Confidential"])
            and dest.type not in excl_types
            and dest.type != "internal"
            and not dest.approved
        ):
            ok_scope, scope_desc = check_scope(p5)
            if ok_scope:
                scope_notes.append(f"P-005 {scope_desc}")
                extra = (
                    [f"Provided approval {approval.approval_id} expired on {approval.valid_to} (invalidated by P-007)"]
                    if approval_expired and approval
                    else []
                )
                return finalize(
                    p5.outcome,
                    p5,
                    f"{asset.classification} asset shared/transferred to unapproved {dest.type} destination '{dest.name}' without valid approval [{scope_desc}]",
                    "Restrict external sharing link, revoke access if applicable, notify data owner, and escalate case.",
                    extra,
                )

    # Evaluate any additional custom enabled likely_violation policies created by users
    for pid, pol in policies_by_id.items():
        if pid in {"P-001", "P-002", "P-003", "P-004", "P-005", "P-006", "P-007", "P-008", "P-009", "P-010"}:
            continue
        if pol.outcome == "likely_violation":
            cond = json.loads(pol.condition_json or "{}")
            if _match_generic_condition(cond, activity, asset, dest):
                ok_scope, scope_desc = check_scope(pol)
                if ok_scope:
                    scope_notes.append(f"{pol.policy_id} {scope_desc}")
                    return finalize(
                        pol.outcome,
                        pol,
                        f"Custom policy {pol.policy_id} matched [{scope_desc}]",
                        "Review violation under custom policy and open governance case.",
                    )

    # =========================================================================
    # PRECEDENCE 4: Unusual or reviewable context -> needs_review
    # =========================================================================
    # P-010: Duplicate asset hash in >2 locations
    if "P-010" in policies_by_id:
        p10 = policies_by_id["P-010"]
        cond = json.loads(p10.condition_json)
        min_locs = int(cond.get("min_locations", 3))
        if len(distinct_loc_names) >= min_locs:
            ok_scope, scope_desc = check_scope(p10)
            if ok_scope:
                scope_notes.append(f"P-010 {scope_desc}")
                return finalize(
                    p10.outcome,
                    p10,
                    f"Asset SHA-256 hash ({asset.sha256_hash[:12]}...) detected across {len(distinct_loc_names)} locations: {', '.join(distinct_loc_names)} [{scope_desc}]",
                    "Correlate duplicate storage locations with data owner and consolidate/purge redundant copies.",
                    [f"Duplicate copies exist across {len(distinct_loc_names)} repositories; confirm authoritative source."],
                )

    # P-004: Bulk download above role baseline without approval/audit window
    if "P-004" in policies_by_id and role is not None:
        p4 = policies_by_id["P-004"]
        cond = json.loads(p4.condition_json)
        baseline_bytes = role.baseline_download_mb * 1_000_000 * float(cond.get("multiplier", 1.0))
        if activity.action in cond.get("actions", ["download", "copy", "transfer"]) and (activity.bytes or 0) > baseline_bytes:
            ok_scope, scope_desc = check_scope(p4)
            if ok_scope:
                scope_notes.append(f"P-004 {scope_desc}")
                size_mb = round((activity.bytes or 0) / 1_000_000, 1)
                return finalize(
                    p4.outcome,
                    p4,
                    f"Volume {size_mb} MB exceeds {role.name} baseline ({role.baseline_download_mb} MB) without pre-approved audit window [{scope_desc}]",
                    "Verify business justification with actor and manager; confirm if retroactive audit approval applies.",
                    [f"Transfer volume ({size_mb} MB) is above role baseline ({role.baseline_download_mb} MB) with partial context only."],
                )

    # P-006: Role/department inconsistent with data classification
    if "P-006" in policies_by_id and role is not None:
        p6 = policies_by_id["P-006"]
        allowed_cls = json.loads(role.allowed_classifications or "[]")
        if asset.classification not in allowed_cls:
            ok_scope, scope_desc = check_scope(p6)
            if ok_scope:
                scope_notes.append(f"P-006 {scope_desc}")
                return finalize(
                    p6.outcome,
                    p6,
                    f"Role '{role.name}' entitlement {allowed_cls} does not include '{asset.classification}' [{scope_desc}]",
                    "Review role-based access entitlement and confirm whether temporary exception is required.",
                    [f"Actor role '{role.name}' typically restricted from {asset.classification} assets."],
                )

    # Contextual fallback: unapproved AI or personal destination when specific prohibition rule was disabled
    if not dest.approved:
        return finalize(
            "needs_review",
            None,
            f"Transfer to unapproved {dest.type} destination '{dest.name}' with no active prohibition rule matching",
            "Review destination approval status and confirm whether policy coverage or exception is needed.",
            [f"Destination '{dest.name}' is unapproved; evaluated contextually because prohibition rule did not trigger."] + scope_notes,
        )

    if approval_expired and approval:
        p7 = policies_by_id.get("P-007")
        p7_scope_ok, p7_scope_desc = check_scope(p7) if p7 else (True, "global scope")
        if p7_scope_ok:
            return finalize(
                "needs_review",
                p7,
                f"Approval {approval.approval_id} expired on {approval.valid_to}; reviewed under P-007 [{p7_scope_desc}]",
                "Request approval renewal from approver.",
            )

    # Custom needs_review policies
    for pid, pol in policies_by_id.items():
        if pid in {"P-001", "P-002", "P-003", "P-004", "P-005", "P-006", "P-007", "P-008", "P-009", "P-010"}:
            continue
        if pol.outcome == "needs_review":
            cond = json.loads(pol.condition_json or "{}")
            if _match_generic_condition(cond, activity, asset, dest):
                ok_scope, scope_desc = check_scope(pol)
                if ok_scope:
                    scope_notes.append(f"{pol.policy_id} {scope_desc}")
                    return finalize(pol.outcome, pol, f"Custom policy {pol.policy_id} matched [{scope_desc}]", "Review activity under custom policy.")

    # =========================================================================
    # PRECEDENCE 5: Otherwise -> permitted
    # =========================================================================
    return finalize(
        "permitted",
        None,
        "No violating or reviewable policy rules matched; destination is approved and ownership is resolved",
        "No action required; retain telemetry record.",
    )


def evaluate_all_activities(db: Session) -> dict[str, int]:
    """Recompute all Decision rows from current DB activities, entities, and policies."""
    policies = db.query(Policy).all()
    employees_by_id = {e.id: e for e in db.query(Employee).all()}
    departments_by_id = {d.id: d for d in db.query(Department).all()}
    roles_by_id = {r.id: r for r in db.query(Role).all()}
    assets = db.query(DataAsset).all()
    assets_by_id = {a.asset_id: a for a in assets}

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

    destinations_by_id = {d.dest_id: d for d in db.query(Destination).all()}
    approvals_by_id = {a.approval_id: a for a in db.query(Approval).all()}

    activities = db.query(Activity).all()
    existing_decisions = {d.activity_id: d for d in db.query(Decision).all()}

    counts = {"permitted": 0, "likely_violation": 0, "needs_review": 0, "insufficient_evidence": 0}

    for act in activities:
        res = evaluate_activity(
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
        counts[res["state"]] = counts.get(res["state"], 0) + 1

        dec = existing_decisions.get(act.activity_id)
        if dec:
            dec.state = res["state"]
            dec.policy_id = res["policy_id"]
            dec.policy_version = res["policy_version"]
            dec.matched_condition = res["matched_condition"]
            dec.evidence_ids = json.dumps(res["evidence_ids"])
            dec.uncertainty = json.dumps(res["uncertainty"])
            dec.recommended_action = res["recommended_action"]
            dec.ownership_status = res["ownership_status"]
            dec.ownership_display = res["ownership_display"]
            dec.six_questions = json.dumps(res["six_questions"])
        else:
            db.add(
                Decision(
                    decision_id=f"DEC-{uuid.uuid4().hex[:10].upper()}",
                    activity_id=act.activity_id,
                    state=res["state"],
                    policy_id=res["policy_id"],
                    policy_version=res["policy_version"],
                    matched_condition=res["matched_condition"],
                    evidence_ids=json.dumps(res["evidence_ids"]),
                    uncertainty=json.dumps(res["uncertainty"]),
                    recommended_action=res["recommended_action"],
                    ownership_status=res["ownership_status"],
                    ownership_display=res["ownership_display"],
                    six_questions=json.dumps(res["six_questions"]),
                )
            )

    db.commit()
    return counts
