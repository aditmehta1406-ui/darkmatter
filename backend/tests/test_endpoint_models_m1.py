from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.migrations import apply_schema_migrations, ensure_endpoint_reference_data
from app.models import Activity, Destination, Organization
from app.seed_loader import load_seed_data_if_empty


def test_m1_schema_and_seed_preservation(tmp_path: Path):
    """Verify Milestone 1 tables, non-destructive column migration, and seed_demo tagging."""
    db_path = tmp_path / "m1_migration.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)

    # Simulate pre-existing legacy tables without new columns
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE activities ("
                "activity_id VARCHAR PRIMARY KEY, raw_id VARCHAR, timestamp_raw VARCHAR NOT NULL, "
                "timestamp VARCHAR NOT NULL, actor_id VARCHAR, action VARCHAR, asset_id VARCHAR, "
                "source VARCHAR, destination VARCHAR, bytes INTEGER, approval_ref VARCHAR, "
                "business_purpose TEXT, raw_payload TEXT NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO activities VALUES "
                "('ACT-LEGACY-1', NULL, '2026-11-01T00:00:00Z', '2026-11-01T00:00:00Z', "
                "'EMP-001', 'access', 'ASSET-001', 'Laptop', 'DEST-INT-001', 100, NULL, 'legacy', '{}')"
            )
        )

    apply_schema_migrations(eng)

    inspector = inspect(eng)
    tables = set(inspector.get_table_names())
    for expected_table in {
        "organizations",
        "endpoints",
        "enrollment_tokens",
        "endpoint_heartbeats",
        "telemetry_ingest_records",
    }:
        assert expected_table in tables

    act_cols = {c["name"] for c in inspector.get_columns("activities")}
    for expected_col in {
        "data_source",
        "endpoint_id",
        "external_event_id",
        "process_name",
        "file_path",
        "file_hash",
        "collection_source",
        "event_category",
    }:
        assert expected_col in act_cols

    Session = sessionmaker(bind=eng, future=True)
    db = Session()
    try:
        ensure_endpoint_reference_data(db)
        legacy_row = db.query(Activity).filter(Activity.activity_id == "ACT-LEGACY-1").first()
        assert legacy_row is not None
        assert legacy_row.data_source == "seed_demo"
        assert db.query(Organization).filter(Organization.org_id == "ORG-DEFAULT").first() is not None
        assert db.query(Destination).filter(Destination.dest_id == "DEST-USB-REMOVABLE").first() is not None
    finally:
        db.close()
        eng.dispose()


def test_m1_fresh_seed_tags_seed_demo(tmp_path: Path):
    db_path = tmp_path / "m1_fresh.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    apply_schema_migrations(eng)
    Session = sessionmaker(bind=eng, future=True)
    db = Session()
    try:
        load_seed_data_if_empty(db, seed_dir=Path(settings.seed_dir))
        ensure_endpoint_reference_data(db)
        acts = db.query(Activity).all()
        assert len(acts) == 100
        assert all(a.data_source == "seed_demo" for a in acts)
    finally:
        db.close()
        eng.dispose()
