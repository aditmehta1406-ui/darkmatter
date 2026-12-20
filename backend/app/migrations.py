"""Idempotent, non-destructive schema migration helper for SQLite & PostgreSQL.

Never drops tables or deletes existing seed/user records. Safely adds new columns
to pre-existing tables and ensures default organization/endpoint destinations exist.
"""

import json
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Activity, Destination, LineageEdge, Organization, Policy


ACTIVITY_NEW_COLUMNS = {
    "data_source": "VARCHAR NOT NULL DEFAULT 'seed_demo'",
    "endpoint_id": "VARCHAR",
    "external_event_id": "VARCHAR",
    "process_name": "VARCHAR",
    "file_path": "TEXT",
    "file_hash": "VARCHAR",
    "collection_source": "VARCHAR",
    "event_category": "VARCHAR",
}

POLICY_NEW_COLUMNS = {
    "department_scope": "TEXT DEFAULT '[]'",
    "asset_scope": "TEXT DEFAULT '[]'",
    "endpoint_enforceable": "BOOLEAN DEFAULT FALSE",
}

POLICY_VERSION_NEW_COLUMNS = {
    "department_scope": "TEXT DEFAULT '[]'",
    "asset_scope": "TEXT DEFAULT '[]'",
    "endpoint_enforceable": "BOOLEAN DEFAULT FALSE",
}

VENDOR_NEW_COLUMNS = {
    "description": "TEXT DEFAULT ''",
}

APPROVAL_NEW_COLUMNS = {
    "status": "VARCHAR DEFAULT 'active'",
    "evidence_refs": "TEXT DEFAULT '[]'",
}


def _ensure_columns(engine: Engine, table_name: str, columns_ddl: dict[str, str]) -> None:
    inspector = inspect(engine)
    if table_name not in inspector.get_table_names():
        return
    existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
    with engine.begin() as conn:
        for col_name, ddl in columns_ddl.items():
            if col_name not in existing_cols:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {ddl}"))


def apply_schema_migrations(engine: Engine) -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns(engine, "activities", ACTIVITY_NEW_COLUMNS)
    _ensure_columns(engine, "policies", POLICY_NEW_COLUMNS)
    _ensure_columns(engine, "policy_versions", POLICY_VERSION_NEW_COLUMNS)
    _ensure_columns(engine, "vendors", VENDOR_NEW_COLUMNS)
    _ensure_columns(engine, "approvals", APPROVAL_NEW_COLUMNS)


def ensure_endpoint_reference_data(db: Session) -> None:
    """Seed default organization and removable-media / endpoint destinations idempotently."""
    if db.query(Organization).filter(Organization.org_id == "ORG-DEFAULT").first() is None:
        db.add(Organization(org_id="ORG-DEFAULT", name="DARKMATTER Enterprise"))

    if db.query(Destination).filter(Destination.dest_id == "DEST-USB-REMOVABLE").first() is None:
        db.add(
            Destination(
                dest_id="DEST-USB-REMOVABLE",
                name="Removable USB / External Drive",
                type="external_media",
                category="removable_media",
                approved=False,
            )
        )
    if db.query(Destination).filter(Destination.dest_id == "DEST-ENDPOINT-LOCAL").first() is None:
        db.add(
            Destination(
                dest_id="DEST-ENDPOINT-LOCAL",
                name="Managed Endpoint Local Workspace",
                type="internal",
                category="internal_system",
                approved=True,
            )
        )
    db.commit()


PROMPT_ACTIVITY_IDS = {"ACT-035", "ACT-042", "ACT-043", "ACT-044", "ACT-046", "ACT-048", "ACT-049"}


def ensure_gap_closure_updates(db: Session) -> bool:
    """Idempotently align pre-existing starter DB records with gap-closure features without destructive resets."""
    changed = False

    p1 = db.query(Policy).filter(Policy.policy_id == "P-001").first()
    if p1:
        try:
            cond = json.loads(p1.condition_json or "{}")
        except (ValueError, TypeError):
            cond = {}
        actions = cond.get("actions")
        if isinstance(actions, list) and "prompt" not in actions and set(actions) == {"upload", "share", "transfer", "sync"}:
            cond["actions"] = [*actions, "prompt"]
            p1.condition_json = json.dumps(cond)
            changed = True

    seed_acts = (
        db.query(Activity)
        .filter(Activity.activity_id.in_(PROMPT_ACTIVITY_IDS), Activity.data_source == "seed_demo")
        .all()
    )
    for act in seed_acts:
        if act.action != "prompt":
            act.action = "prompt"
            try:
                raw_obj = json.loads(act.raw_payload or "{}")
                if isinstance(raw_obj, dict):
                    raw_obj["action"] = "prompt"
                    act.raw_payload = json.dumps(raw_obj)
            except (ValueError, TypeError):
                pass
            changed = True

    if db.query(LineageEdge).filter(LineageEdge.relation == "department_membership").count() == 0:
        changed = True

    if changed:
        db.commit()
    return changed
