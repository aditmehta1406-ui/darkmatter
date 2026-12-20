# Scoring & Decision Specification — Project DARKMATTER

## 1. Decision Precedence (Strict Evaluation Order)
Every activity record is evaluated deterministically by `backend/app/decision_engine.py` using live database entities and enabled `policies` rows:

1. **Precedence 1 (`insufficient_evidence`)**:
   - Missing required telemetry fields (`timestamp`, `actor_id`, `action`, `asset_id`, `destination`) or uncatalogued asset/actor/destination.
   - Supplied `approval_ref` cannot be found in `approvals`.
   - Rule `P-008` enabled and asset ownership is missing or conflicting across sources (never invent an owner; explicitly label `Unresolved`).
2. **Precedence 2 (`permitted`)**:
   - Valid, in-scope, unexpired approval/exception exists (`valid_from <= activity.timestamp <= valid_to` and scope constraints match).
   - Or Rule `P-009` enabled and `asset.classification == "Public"`.
3. **Precedence 3 (`likely_violation`)**:
   - Any enabled `likely_violation` policy (`P-001`, `P-002`, `P-003`, `P-005`, or custom rule) matches and no valid exception exists.
   - Expired approvals (`activity.timestamp > approval.valid_to`) are invalidated per `P-007` and treated as **no approval**.
4. **Precedence 4 (`needs_review`)**:
   - Any enabled contextual/review rule matches: `P-010` (same asset SHA-256 hash in >2 locations), `P-004` (bulk volume above role baseline without audit window), `P-006` (role/classification mismatch), or unapproved destination without an active prohibition rule.
5. **Precedence 5 (`permitted`)**:
   - Default fallback when no missing fields, violations, or review anomalies match.

## 2. Six-Question Investigation Framework
Every `Decision` computes a structured `six_questions` payload:
1. **What happened?** — Concise narrative from normalized event, actor, asset, source, destination, bytes, and purpose.
2. **Which policy applies?** — Matched `policy_id`, `version`, condition summary, and approval/exception status.
3. **Who owns the data?** — Catalog owner & custodian, or `Unresolved` when missing/conflicting (`P-008`).
4. **What evidence supports it?** — Exact `activity_id`, normalized/raw timestamps, asset, destination, policy version, approval record, and duplicate locations.
5. **What remains uncertain?** — Explicit list of missing fields, expired approvals, conflicting owners, or partial context.
6. **What action is required?** — Proportionate remediation recommendation.

## 3. Policy Department & Asset Scope Semantics
Every policy stores `department_scope` (JSON list of department IDs) and `asset_scope` (JSON list of asset IDs and/or classification labels):

- **Empty `department_scope` (`[]`)**: Global — applies to all departments and non-employee/vendor actors.
- **Non-empty `department_scope`**: Applies only when the actor is an employee whose `department_id` belongs to `department_scope`.
- **Empty `asset_scope` (`[]`)**: Global — applies to all catalogued data assets.
- **Non-empty `asset_scope`**: Applies only when `asset.asset_id` or `asset.classification` belongs to `asset_scope`.
- **Combined scopes**: Evaluated with logical **AND** — both constraints must match for the rule to fire. Scope matches and skipped-by-scope decisions are recorded inside `six_questions["what_evidence_supports_it"]["scope_evaluation"]`.
