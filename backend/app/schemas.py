from typing import Any
from pydantic import BaseModel, Field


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
    severity: str = "medium"
    outcome: str = "needs_review"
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
