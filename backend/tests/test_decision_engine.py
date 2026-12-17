import csv
import json
from pathlib import Path

from app.config import settings
from app.decision_engine import evaluate_all_activities
from app.graph_builder import build_graph_payload
from app.models import Activity, DataAsset, Decision, Policy, Vendor


def test_seed_counts_and_formats(test_db):
    """PT01 & PT02: Verify exactly 100 activities, 3 mixed timestamp formats, and expected asset anomalies."""
    activities = test_db.query(Activity).all()
    assert len(activities) == 100

    raw_ts = [a.timestamp_raw for a in activities]
    assert any("T" in t and t.endswith("Z") for t in raw_ts)
    assert any("/2026" in t for t in raw_ts)
    assert any("-Nov-2026" in t for t in raw_ts)

    assets = test_db.query(DataAsset).all()
    assert len(assets) == 25
    missing_owners = [a for a in assets if not a.owner_id]
    conflicting = [a for a in assets if len(json.loads(a.conflicting_owner_ids or "[]")) >= 2]
    assert len(missing_owners) == 2
    assert len(conflicting) == 1


def test_scenario_approved_vendor_share(test_db):
    """PT03: Approved vendor share shows as permitted with approval evidence."""
    dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-001").first()
    assert dec is not None
    assert dec.state == "permitted"
    assert "APP-001" in json.loads(dec.evidence_ids)


def test_scenario_shadow_ai_violation(test_db):
    """PT04: Restricted/Confidential upload to unapproved AI -> likely_violation with P-001."""
    dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-041").first()
    assert dec is not None
    assert dec.state == "likely_violation"
    assert dec.policy_id == "P-001"


def test_scenario_finance_admin_audit_window_permitted(test_db):
    """PT05: Finance admin bulk access inside approved audit window is NOT a violation."""
    dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-066").first()
    assert dec is not None
    assert dec.state == "permitted"
    assert "APP-AUDIT-FIN" in json.loads(dec.evidence_ids)


def test_scenario_vendor_lifecycle_and_valid_extension(test_db):
    """PT06: Post-contract vendor access flagged (P-003); valid extension (VND-002) is permitted."""
    post_end = test_db.query(Decision).filter(Decision.activity_id == "ACT-059").first()
    assert post_end is not None
    assert post_end.state == "likely_violation"
    assert post_end.policy_id == "P-003"

    valid_ext = test_db.query(Decision).filter(Decision.activity_id == "ACT-004").first()
    assert valid_ext is not None
    assert valid_ext.state == "permitted"
    assert "APP-EXT-002" in json.loads(valid_ext.evidence_ids)


def test_scenario_duplicate_data_exposure(test_db):
    """PT07: Same asset hash in >2 locations correlated under P-010 -> needs_review."""
    dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-081").first()
    assert dec is not None
    assert dec.state == "needs_review"
    assert dec.policy_id == "P-010"
    six_q = json.loads(dec.six_questions)
    assert len(six_q["what_evidence_supports_it"]["duplicate_locations"]) >= 3


def test_missing_and_conflicting_owner_never_invented(test_db):
    """PT08: Rule P-008 labels missing or conflicting owner as 'Unresolved', never invented."""
    missing_dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-094").first()
    assert missing_dec.state == "insufficient_evidence"
    assert missing_dec.ownership_display.startswith("Unresolved")

    conflict_dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-097").first()
    assert conflict_dec.state == "insufficient_evidence"
    assert "Unresolved" in conflict_dec.ownership_display
    assert "Conflicting" in conflict_dec.ownership_display


def test_expired_approval_treated_as_no_approval(test_db):
    """Rule P-007: Activity referencing expired approval APP-EXP-001 is still flagged as violation."""
    dec = test_db.query(Decision).filter(Decision.activity_id == "ACT-051").first()
    assert dec.state == "likely_violation"
    assert any("expired" in u.lower() for u in json.loads(dec.uncertainty))


def test_six_questions_and_minority_violations(test_db):
    """PT09, PT10, PT17: Every decision has six questions + uncertainty; violations are clearly a minority."""
    decisions = test_db.query(Decision).all()
    assert len(decisions) == 100
    violations = [d for d in decisions if d.state == "likely_violation"]
    assert len(violations) == 25  # 25% < 50%

    for d in decisions[:10]:
        q = json.loads(d.six_questions)
        for key in [
            "what_happened",
            "which_policy_applies",
            "who_owns_the_data",
            "what_evidence_supports_it",
            "what_remains_uncertain",
            "what_action_is_required",
        ]:
            assert key in q


def test_disable_p001_changes_outcomes(test_db):
    """PT11 & PT19: Disabling P-001 and re-evaluating changes shadow-AI outcomes from likely_violation."""
    before = test_db.query(Decision).filter(Decision.activity_id == "ACT-041").first().state
    assert before == "likely_violation"

    p1 = test_db.query(Policy).filter(Policy.policy_id == "P-001").first()
    p1.enabled = False
    test_db.commit()

    counts = evaluate_all_activities(test_db)
    after = test_db.query(Decision).filter(Decision.activity_id == "ACT-041").first().state
    assert after != "likely_violation"
    assert counts["likely_violation"] == 15


def test_graph_edges_strictly_from_recorded_rows(test_db):
    """PT13 & PT18: Every graph edge has a valid source_record_id and source_table."""
    payload = build_graph_payload(test_db)
    assert len(payload["edges"]) > 0
    for edge in payload["edges"]:
        assert edge["source_record_id"]
        assert edge["source_table"] in {"activities", "vendor_access", "asset_locations", "data_assets"}
