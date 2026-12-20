from typing import Any
from pydantic import BaseModel, Field, field_validator

VALID_CLASSIFICATIONS = {"Public", "Internal", "Confidential", "Restricted"}
VALID_ACTIVITY_ACTIONS = {"access", "download", "upload", "share", "copy", "sync", "transfer", "prompt"}


class LoginRequest(BaseModel):
    username: str
    password: str


class BootstrapAdminRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(default="Workspace Administrator", min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=2, max_length=120)
    role: str = Field(pattern="^(admin|reviewer|analyst|read_only)$")
    password: str = Field(min_length=10, max_length=128)
    department_id: str | None = "DEPT-OPS"


class UserUpdateRequest(BaseModel):
    role: str | None = Field(default=None, pattern="^(admin|reviewer|analyst|read_only)$")
    active: bool | None = None
    display_name: str | None = Field(default=None, min_length=2, max_length=120)


class UserPasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=10, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    display_name: str
    role: str


class PolicyCreateOrUpdate(BaseModel):
    policy_id: str | None = None
    name: str
    description: str = ""
    condition_json: dict[str, Any] = Field(default_factory=dict)
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    outcome: str = Field(default="needs_review", pattern="^(permitted|likely_violation|needs_review|insufficient_evidence)$")
    enabled: bool = True
    change_note: str = "Policy updated"


class CaseCreateRequest(BaseModel):
    activity_id: str
    title: str | None = None
    priority: str = "medium"
    assignee: str | None = None


class CaseUpdateRequest(BaseModel):
    status: str | None = None  # open, in_triage, pending_approval, closed
    priority: str | None = None
    assignee: str | None = None
    evidence_refs: list[str] | None = None
    approvals: list[str] | None = None
    corrective_actions: list[str] | None = None
    closure_reason: str | None = None


class CaseNoteCreate(BaseModel):
    note_text: str


class ReviewerOverrideRequest(BaseModel):
    override_state: str  # permitted, likely_violation, needs_review, insufficient_evidence
    reason: str


class RetentionUpdateRequest(BaseModel):
    retention_days: int = Field(ge=1, le=3650)
    purge_expired: bool = False


class EnrollmentTokenCreateRequest(BaseModel):
    intended_device_name: str | None = Field(default=None, max_length=120)
    expires_hours: int = Field(default=24, ge=1, le=720)
    org_id: str = Field(default="ORG-DEFAULT", min_length=2, max_length=64)


class EndpointEnrollRequest(BaseModel):
    enrollment_token: str = Field(min_length=10, max_length=256)
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    device_name: str = Field(min_length=1, max_length=150)
    hostname: str = Field(min_length=1, max_length=150)
    os_version: str = Field(min_length=2, max_length=200)
    agent_version: str = Field(default="1.0.0", min_length=1, max_length=40)
    ip_address: str | None = Field(default=None, max_length=64)


class EndpointHeartbeatRequest(BaseModel):
    monitoring_status: str = Field(pattern="^(healthy|degraded|paused|unavailable|disabled)$")
    sync_status: str = Field(pattern="^(synced|pending|error|offline)$")
    queue_depth: int = Field(default=0, ge=0, le=1000000)
    cpu_pct: str | None = Field(default=None, max_length=20)
    memory_mb: int | None = Field(default=None, ge=0, le=1048576)
    agent_version: str = Field(default="1.0.0", max_length=40)
    collector_states: dict[str, str] = Field(default_factory=dict)
    last_error: str | None = Field(default=None, max_length=1000)
    ip_address: str | None = Field(default=None, max_length=64)


class TelemetryEventIn(BaseModel):
    event_id: str = Field(min_length=4, max_length=128)
    timestamp: str = Field(min_length=10, max_length=64)
    event_category: str = Field(pattern="^(file_activity|removable_media|process_egress|app_context)$")
    action: str = Field(min_length=2, max_length=40)
    file_name: str | None = Field(default=None, max_length=260)
    file_path: str | None = Field(default=None, max_length=1024)
    file_hash: str | None = Field(default=None, max_length=128)
    bytes: int | None = Field(default=None, ge=0)
    process_name: str | None = Field(default=None, max_length=200)
    source: str | None = Field(default=None, max_length=200)
    destination_hint: str | None = Field(default=None, max_length=200)
    user_context: str | None = Field(default=None, max_length=150)
    collection_source: str = Field(min_length=2, max_length=120)
    business_purpose: str | None = Field(default=None, max_length=500)
    approval_ref: str | None = Field(default=None, max_length=64)


class TelemetryBatchRequest(BaseModel):
    batch_id: str | None = Field(default=None, max_length=64)
    events: list[TelemetryEventIn] = Field(min_length=1, max_length=200)


class EndpointActionRequest(BaseModel):
    reason: str = Field(default="Administrator action", min_length=2, max_length=500)


class PolicyCreateOrUpdateV2(PolicyCreateOrUpdate):
    department_scope: list[str] = Field(default_factory=list)
    asset_scope: list[str] = Field(default_factory=list)
    endpoint_enforceable: bool = False


class RoleCreateRequest(BaseModel):
    id: str | None = Field(default=None, min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    baseline_download_mb: int = Field(ge=0, le=1_000_000)
    allowed_classifications: list[str] = Field(min_length=1)

    @field_validator("allowed_classifications")
    @classmethod
    def check_classifications(cls, vals: list[str]) -> list[str]:
        cleaned = [v.strip() for v in vals if v and v.strip()]
        if not cleaned:
            raise ValueError("allowed_classifications must contain at least one classification")
        invalid = [v for v in cleaned if v not in VALID_CLASSIFICATIONS]
        if invalid:
            raise ValueError(f"Invalid classifications: {invalid}. Allowed: {sorted(VALID_CLASSIFICATIONS)}")
        return list(dict.fromkeys(cleaned))


class RoleUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    baseline_download_mb: int = Field(ge=0, le=1_000_000)
    allowed_classifications: list[str] = Field(min_length=1)

    @field_validator("allowed_classifications")
    @classmethod
    def check_classifications(cls, vals: list[str]) -> list[str]:
        cleaned = [v.strip() for v in vals if v and v.strip()]
        if not cleaned:
            raise ValueError("allowed_classifications must contain at least one classification")
        invalid = [v for v in cleaned if v not in VALID_CLASSIFICATIONS]
        if invalid:
            raise ValueError(f"Invalid classifications: {invalid}. Allowed: {sorted(VALID_CLASSIFICATIONS)}")
        return list(dict.fromkeys(cleaned))


class VendorUpsertRequest(BaseModel):
    vendor_id: str | None = Field(default=None, min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    contract_start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    contract_end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    dsa_flag: bool = False
    approved_destinations: list[str] = Field(default_factory=list)
    extension_record: dict[str, Any] | None = None

    @field_validator("contract_end")
    @classmethod
    def check_dates(cls, v: str, info) -> str:
        start = info.data.get("contract_start")
        if start and v < start:
            raise ValueError("contract_end must not precede contract_start")
        return v


class VendorGrantCreateRequest(BaseModel):
    asset_workspace: str = Field(min_length=2, max_length=200)
    granted_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class VendorGrantRevokeRequest(BaseModel):
    revoked_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class ApprovalUpsertRequest(BaseModel):
    approval_id: str | None = Field(default=None, min_length=2, max_length=64)
    scope: dict[str, Any] = Field(default_factory=dict)
    valid_from: str = Field(min_length=10, max_length=64)
    valid_to: str = Field(min_length=10, max_length=64)
    approver: str = Field(min_length=2, max_length=150)
    reason: str = Field(min_length=3, max_length=1000)
    status: str = Field(default="active", pattern="^(active|revoked|expired)$")
    evidence_refs: list[str] = Field(default_factory=list)
