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
    description = Column(Text, default="")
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
    department_scope = Column(Text, default="[]")  # JSON list of department IDs
    asset_scope = Column(Text, default="[]")       # JSON list of asset IDs / classifications
    endpoint_enforceable = Column(Boolean, default=False)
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
    department_scope = Column(Text, default="[]")
    asset_scope = Column(Text, default="[]")
    endpoint_enforceable = Column(Boolean, default=False)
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
    status = Column(String, default="active")         # active, revoked, expired
    evidence_refs = Column(Text, default="[]")        # JSON list of evidence references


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
    data_source = Column(String, default="seed_demo", nullable=False, index=True)  # seed_demo | csv_import | endpoint_telemetry
    endpoint_id = Column(String, ForeignKey("endpoints.endpoint_id"), nullable=True, index=True)
    external_event_id = Column(String, nullable=True, index=True)
    process_name = Column(String, nullable=True)
    file_path = Column(Text, nullable=True)
    file_hash = Column(String, nullable=True)
    collection_source = Column(String, nullable=True)
    event_category = Column(String, nullable=True)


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


class Organization(Base):
    __tablename__ = "organizations"

    org_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class Endpoint(Base):
    __tablename__ = "endpoints"

    endpoint_id = Column(String, primary_key=True)
    org_id = Column(String, ForeignKey("organizations.org_id"), nullable=False, index=True)
    device_name = Column(String, nullable=False)
    hostname = Column(String, nullable=False)
    os_version = Column(String, nullable=False)
    agent_version = Column(String, default="1.0.0", nullable=False)
    enrolled_user = Column(String, nullable=True)
    enrolled_employee_id = Column(String, nullable=True)
    status = Column(String, default="pending_enrollment", nullable=False, index=True)  # pending_enrollment | active | offline | disabled | revoked
    monitoring_status = Column(String, default="healthy", nullable=False)  # healthy | degraded | paused | unavailable | disabled
    sync_status = Column(String, default="synced", nullable=False)  # synced | pending | error | offline
    credential_hash = Column(String, nullable=False)
    credential_prefix = Column(String, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)
    last_sync_at = Column(DateTime, nullable=True)
    enrolled_at = Column(DateTime, default=utcnow)
    revoked_at = Column(DateTime, nullable=True)
    revoked_by = Column(String, nullable=True)
    revoke_reason = Column(Text, nullable=True)
    ip_address = Column(String, nullable=True)
    metadata_json = Column(Text, default="{}")


class EnrollmentToken(Base):
    __tablename__ = "enrollment_tokens"

    token_id = Column(String, primary_key=True)
    org_id = Column(String, ForeignKey("organizations.org_id"), nullable=False, index=True)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    token_prefix = Column(String, nullable=False)
    intended_device_name = Column(String, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    used_by_endpoint_id = Column(String, ForeignKey("endpoints.endpoint_id"), nullable=True)
    revoked = Column(Boolean, default=False)


class EndpointHeartbeat(Base):
    __tablename__ = "endpoint_heartbeats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(String, ForeignKey("endpoints.endpoint_id"), nullable=False, index=True)
    recorded_at = Column(DateTime, default=utcnow, index=True)
    monitoring_status = Column(String, nullable=False)
    sync_status = Column(String, nullable=False)
    queue_depth = Column(Integer, default=0)
    cpu_pct = Column(String, nullable=True)
    memory_mb = Column(Integer, nullable=True)
    agent_version = Column(String, nullable=False)
    collector_states_json = Column(Text, default="{}")
    last_error = Column(Text, nullable=True)


class TelemetryIngestRecord(Base):
    __tablename__ = "telemetry_ingest_records"

    ingest_id = Column(String, primary_key=True)
    endpoint_id = Column(String, ForeignKey("endpoints.endpoint_id"), nullable=False, index=True)
    event_id = Column(String, nullable=False, index=True)
    batch_id = Column(String, nullable=False, index=True)
    received_at = Column(DateTime, default=utcnow, index=True)
    event_timestamp = Column(String, nullable=False)
    event_category = Column(String, nullable=False)
    validation_status = Column(String, nullable=False)  # accepted | duplicate_skipped | rejected_revoked | rejected_invalid
    rejection_reason = Column(Text, nullable=True)
    activity_id = Column(String, ForeignKey("activities.activity_id"), nullable=True)
    raw_payload = Column(Text, nullable=False)
