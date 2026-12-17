from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Department(Base):
    __tablename__ = "departments"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    head_employee_id = Column(String, nullable=True)
    risk_tier = Column(String, default="standard")


class Role(Base):
    __tablename__ = "roles"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    baseline_download_mb = Column(Integer, default=50)
    allowed_classifications = Column(Text, default="[]")  # JSON list
    description = Column(Text, default="")


class Employee(Base):
    __tablename__ = "employees"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    department_id = Column(String, ForeignKey("departments.id"), nullable=False)
    role_id = Column(String, ForeignKey("roles.id"), nullable=False)
    manager_id = Column(String, nullable=True)
    groups = Column(Text, default="[]")  # JSON list


class DataAsset(Base):
    __tablename__ = "data_assets"

    asset_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    classification = Column(String, nullable=False)  # Public, Internal, Confidential, Restricted
    owner_id = Column(String, nullable=True)
    custodian_id = Column(String, nullable=True)
    conflicting_owner_ids = Column(Text, default="[]")  # JSON list if conflicting sources exist
    sha256_hash = Column(String, nullable=False)
    location = Column(String, nullable=False)


class AssetLocation(Base):
    __tablename__ = "asset_locations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_id = Column(String, ForeignKey("data_assets.asset_id"), nullable=False, index=True)
    location_name = Column(String, nullable=False)
    location_type = Column(String, default="storage")
    recorded_at = Column(String, nullable=False)
    source_record_id = Column(String, nullable=False)


class Vendor(Base):
    __tablename__ = "vendors"

    vendor_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    contract_start = Column(String, nullable=False)  # YYYY-MM-DD
    contract_end = Column(String, nullable=False)    # YYYY-MM-DD
    dsa_flag = Column(Boolean, default=False)
    approved_destinations = Column(Text, default="[]")  # JSON list of dest_ids
    extension_record = Column(Text, nullable=True)      # JSON dict or null


class VendorAccess(Base):
    __tablename__ = "vendor_access"

    grant_id = Column(String, primary_key=True)
    vendor_id = Column(String, ForeignKey("vendors.vendor_id"), nullable=False)
    asset_workspace = Column(String, nullable=False)
    granted_on = Column(String, nullable=False)
    revoked_on = Column(String, nullable=True)


class Destination(Base):
    __tablename__ = "destinations"

    dest_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)       # internal, cloud, vendor, AI, personal
    category = Column(String, nullable=False)   # internal_system, approved_cloud, approved_vendor_workspace, approved_enterprise_ai, unapproved_external_ai, personal_email, personal_cloud
    approved = Column(Boolean, default=False)


class Policy(Base):
    __tablename__ = "policies"

    policy_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    version = Column(Integer, default=1, nullable=False)
    condition_json = Column(Text, nullable=False)  # JSON condition spec
    severity = Column(String, default="high")      # low, medium, high, critical
    outcome = Column(String, nullable=False)       # permitted, likely_violation, needs_review, insufficient_evidence
    enabled = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=utcnow)
    updated_by = Column(String, default="system")


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    policy_id = Column(String, ForeignKey("policies.policy_id"), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    condition_json = Column(Text, nullable=False)
    severity = Column(String, nullable=False)
    outcome = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False)
    changed_by = Column(String, nullable=False)
    changed_at = Column(DateTime, default=utcnow)
    change_note = Column(Text, default="")


class Approval(Base):
    __tablename__ = "approvals"

    approval_id = Column(String, primary_key=True)
    scope = Column(Text, nullable=False)       # JSON dict: actor_id, asset_id, destination, action, audit_window, classification
    valid_from = Column(String, nullable=False)  # ISO date/datetime
    valid_to = Column(String, nullable=False)
    approver = Column(String, nullable=False)
    reason = Column(Text, nullable=False)


class RawActivityImport(Base):
    __tablename__ = "raw_activity_imports"

    raw_id = Column(String, primary_key=True)
    batch_id = Column(String, nullable=False, index=True)
    imported_at = Column(DateTime, default=utcnow)
    imported_by = Column(String, nullable=False)
    source_filename = Column(String, nullable=False)
    raw_payload = Column(Text, nullable=False)
    parse_status = Column(String, nullable=False)  # valid, malformed, duplicate_skipped
    error_detail = Column(Text, nullable=True)


class Activity(Base):
    __tablename__ = "activities"

    activity_id = Column(String, primary_key=True)
    raw_id = Column(String, ForeignKey("raw_activity_imports.raw_id"), nullable=True)
    timestamp_raw = Column(String, nullable=False)
    timestamp = Column(String, nullable=False, index=True)  # Normalised UTC ISO-8601
    actor_id = Column(String, nullable=True, index=True)
    action = Column(String, nullable=True)
    asset_id = Column(String, nullable=True, index=True)
    source = Column(String, nullable=True)
    destination = Column(String, nullable=True, index=True)
    bytes = Column(Integer, nullable=True)
    approval_ref = Column(String, nullable=True)
    business_purpose = Column(Text, nullable=True)
    raw_payload = Column(Text, nullable=False)


class Decision(Base):
    __tablename__ = "decisions"

    decision_id = Column(String, primary_key=True)
    activity_id = Column(String, ForeignKey("activities.activity_id"), unique=True, nullable=False, index=True)
    state = Column(String, nullable=False, index=True)  # permitted, likely_violation, needs_review, insufficient_evidence
    policy_id = Column(String, nullable=True)
    policy_version = Column(Integer, nullable=True)
    matched_condition = Column(Text, nullable=True)
    evidence_ids = Column(Text, default="[]")       # JSON list
    uncertainty = Column(Text, default="[]")        # JSON list
    recommended_action = Column(Text, nullable=False)
    ownership_status = Column(String, nullable=False)   # resolved, unresolved_missing, unresolved_conflicting
    ownership_display = Column(String, nullable=False)
    six_questions = Column(Text, nullable=False)        # JSON dict
    computed_at = Column(DateTime, default=utcnow)


class Case(Base):
    __tablename__ = "cases"

    case_id = Column(String, primary_key=True)
    activity_id = Column(String, ForeignKey("activities.activity_id"), nullable=False, index=True)
    decision_id = Column(String, ForeignKey("decisions.decision_id"), nullable=False)
    title = Column(String, nullable=False)
    status = Column(String, default="open", nullable=False)  # open, in_triage, pending_approval, closed
    priority = Column(String, default="medium")
    assignee = Column(String, nullable=True)
    evidence_refs = Column(Text, default="[]")      # JSON list
    approvals = Column(Text, default="[]")          # JSON list
    corrective_actions = Column(Text, default="[]") # JSON list
    closure_reason = Column(Text, nullable=True)
    reviewer_override_state = Column(String, nullable=True)
    reviewer_override_reason = Column(Text, nullable=True)
    reviewer_override_by = Column(String, nullable=True)
    reviewer_override_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow)
    closed_at = Column(DateTime, nullable=True)

    notes = relationship("CaseNote", back_populates="case", cascade="all, delete-orphan")


class CaseNote(Base):
    __tablename__ = "case_notes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(String, ForeignKey("cases.case_id"), nullable=False, index=True)
    author = Column(String, nullable=False)
    note_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow)

    case = relationship("Case", back_populates="notes")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=utcnow, index=True)
    who = Column(String, nullable=False)
    role = Column(String, nullable=False)
    what = Column(String, nullable=False)        # import, edit, decision, approval, evidence_view, report_generation, case_create, case_update, override, retention, login
    object_type = Column(String, nullable=False)
    object_id = Column(String, nullable=False)
    before_json = Column(Text, nullable=True)
    after_json = Column(Text, nullable=True)


class LineageEdge(Base):
    __tablename__ = "lineage_edges"

    edge_id = Column(String, primary_key=True)
    from_node = Column(String, nullable=False, index=True)
    from_type = Column(String, nullable=False)
    to_node = Column(String, nullable=False, index=True)
    to_type = Column(String, nullable=False)
    relation = Column(String, nullable=False)       # activity, vendor_access, asset_location, ownership
    source_record_id = Column(String, nullable=False)
    source_table = Column(String, nullable=False)
    metadata_json = Column(Text, default="{}")


class UserAccount(Base):
    __tablename__ = "user_accounts"

    username = Column(String, primary_key=True)
    display_name = Column(String, nullable=False)
    role = Column(String, nullable=False)  # analyst, reviewer, admin, read_only
    password_hash = Column(String, nullable=False)
    department_id = Column(String, nullable=True)
    active = Column(Boolean, default=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=utcnow)
    updated_by = Column(String, default="system")
