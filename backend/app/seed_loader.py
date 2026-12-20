import csv
import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.auth import maybe_bootstrap_admin_from_env
from app.config import settings
from app.schemas import VALID_ACTIVITY_ACTIONS
from app.models import (
    Activity,
    Approval,
    AssetLocation,
    AuditLog,
    DataAsset,
    Department,
    Destination,
    Employee,
    Policy,
    PolicyVersion,
    RawActivityImport,
    Role,
    SystemSetting,
    Vendor,
    VendorAccess,
)

TIMESTAMP_FORMATS = [
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S",
    "%m/%d/%Y %I:%M %p",
    "%d-%b-%Y %H:%M:%S",
    "%Y-%m-%d",
]

SAFE_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_text_field(val: Any) -> str:
    """Safely normalize imported text without executing any embedded script/formula."""
    if val is None:
        return ""
    text = str(val).strip()
    # Neutralize HTML/script tags and spreadsheet formula injection characters
    text = re.sub(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", "[sanitized-script]", text, flags=re.IGNORECASE | re.DOTALL)
    if text.startswith(SAFE_CSV_FORMULA_PREFIXES) and not re.match(r"^-\d+(\.\d+)?$", text):
        text = "'" + text
    return text


def normalize_timestamp(ts_raw: str) -> str:
    """Normalize mixed timestamp formats to UTC ISO-8601 string."""
    ts_raw = (ts_raw or "").strip()
    if not ts_raw:
        raise ValueError("Empty timestamp")
    try:
        dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        pass

    for fmt in TIMESTAMP_FORMATS:
        try:
            dt = datetime.strptime(ts_raw, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue
    raise ValueError(f"Unrecognized timestamp format: {ts_raw}")


def log_audit(
    db: Session,
    who: str,
    role: str,
    what: str,
    object_type: str,
    object_id: str,
    before_obj: Any = None,
    after_obj: Any = None,
) -> None:
    db.add(
        AuditLog(
            who=who,
            role=role,
            what=what,
            object_type=object_type,
            object_id=object_id,
            before_json=json.dumps(before_obj, default=str) if before_obj is not None else None,
            after_json=json.dumps(after_obj, default=str) if after_obj is not None else None,
        )
    )


def parse_and_import_activities(
    db: Session,
    content_bytes: bytes,
    filename: str,
    imported_by: str,
    role: str,
    allow_seed_ids: bool = True,
    data_source: str = "csv_import",
) -> dict[str, int | list[str]]:
    """Safely parse uploaded CSV or JSON activity records without executing scripts/binaries."""
    lower = filename.lower()
    if not (lower.endswith(".csv") or lower.endswith(".json")):
        raise ValueError("Only .csv and .json files are permitted for activity ingestion.")

    # Reject binary/executable headers or null bytes
    if b"\x00" in content_bytes or content_bytes.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")):
        raise ValueError("Rejected potentially unsafe binary/executable content.")

    text = content_bytes.decode("utf-8-sig", errors="strict")
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    records: list[dict[str, Any]] = []

    if lower.endswith(".json"):
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "activities" in parsed:
            parsed = parsed["activities"]
        if not isinstance(parsed, list):
            raise ValueError("JSON activity import must be a list of activity objects.")
        records = [r for r in parsed if isinstance(r, dict)]
    else:
        reader = csv.DictReader(io.StringIO(text))
        records = [dict(row) for row in reader]

    imported_count = 0
    malformed_count = 0
    duplicate_count = 0
    imported_ids: list[str] = []

    existing_ids = {row[0] for row in db.query(Activity.activity_id).all()}

    for idx, row in enumerate(records, start=1):
        raw_id = f"RAW-{uuid.uuid4().hex[:10].upper()}"
        raw_json = json.dumps(row, default=str)
        activity_id = sanitize_text_field(row.get("activity_id")) or f"ACT-IMP-{uuid.uuid4().hex[:6].upper()}"
        if not allow_seed_ids and activity_id in existing_ids:
            db.add(
                RawActivityImport(
                    raw_id=raw_id,
                    batch_id=batch_id,
                    imported_by=imported_by,
                    source_filename=filename,
                    raw_payload=raw_json,
                    parse_status="duplicate_skipped",
                    error_detail=f"Duplicate activity_id {activity_id}",
                )
            )
            duplicate_count += 1
            continue

        if activity_id in existing_ids:
            db.add(
                RawActivityImport(
                    raw_id=raw_id,
                    batch_id=batch_id,
                    imported_by=imported_by,
                    source_filename=filename,
                    raw_payload=raw_json,
                    parse_status="duplicate_skipped",
                    error_detail=f"Duplicate activity_id {activity_id}",
                )
            )
            duplicate_count += 1
            continue

        ts_raw = sanitize_text_field(row.get("timestamp"))
        try:
            ts_norm = normalize_timestamp(ts_raw)
        except ValueError as exc:
            db.add(
                RawActivityImport(
                    raw_id=raw_id,
                    batch_id=batch_id,
                    imported_by=imported_by,
                    source_filename=filename,
                    raw_payload=raw_json,
                    parse_status="malformed",
                    error_detail=str(exc),
                )
            )
            malformed_count += 1
            continue

        raw_bytes_val = row.get("bytes")
        bytes_int: int | None = None
        if raw_bytes_val not in (None, ""):
            try:
                bytes_int = int(str(raw_bytes_val).strip())
                if bytes_int < 0:
                    bytes_int = None
            except ValueError:
                bytes_int = None

        raw_action = sanitize_text_field(row.get("action")).lower()
        action_aliases = {"ai_prompt": "prompt", "prompt_submit": "prompt", "llm_prompt": "prompt"}
        norm_action = action_aliases.get(raw_action, raw_action)
        if norm_action and norm_action not in VALID_ACTIVITY_ACTIONS:
            db.add(
                RawActivityImport(
                    raw_id=raw_id,
                    batch_id=batch_id,
                    imported_by=imported_by,
                    source_filename=filename,
                    raw_payload=raw_json,
                    parse_status="malformed",
                    error_detail=f"Unsupported action '{raw_action}'",
                )
            )
            malformed_count += 1
            continue

        db.add(
            RawActivityImport(
                raw_id=raw_id,
                batch_id=batch_id,
                imported_by=imported_by,
                source_filename=filename,
                raw_payload=raw_json,
                parse_status="valid",
                error_detail=None,
            )
        )
        db.flush()

        db.add(
            Activity(
                activity_id=activity_id,
                raw_id=raw_id,
                timestamp_raw=ts_raw,
                timestamp=ts_norm,
                actor_id=sanitize_text_field(row.get("actor_id")) or None,
                action=norm_action or None,
                asset_id=sanitize_text_field(row.get("asset_id")) or None,
                source=sanitize_text_field(row.get("source")) or None,
                destination=sanitize_text_field(row.get("destination")) or None,
                bytes=bytes_int,
                approval_ref=sanitize_text_field(row.get("approval_ref")) or None,
                business_purpose=sanitize_text_field(row.get("business_purpose")) or None,
                raw_payload=sanitize_text_field(row.get("raw_payload")) or raw_json,
                data_source=data_source,
                collection_source=data_source,
            )
        )
        existing_ids.add(activity_id)
        imported_ids.append(activity_id)
        imported_count += 1

    log_audit(
        db,
        who=imported_by,
        role=role,
        what="import",
        object_type="activity_batch",
        object_id=batch_id,
        after_obj={
            "filename": filename,
            "imported": imported_count,
            "malformed": malformed_count,
            "duplicates_skipped": duplicate_count,
        },
    )
    db.commit()
    return {
        "batch_id": batch_id,
        "imported": imported_count,
        "malformed": malformed_count,
        "duplicates_skipped": duplicate_count,
        "imported_ids": imported_ids,
    }


def load_seed_data_if_empty(db: Session, seed_dir: Path | None = None) -> bool:
    """Idempotently load all fictional seed CSV/JSON files on first startup without default auth credentials."""
    maybe_bootstrap_admin_from_env(db)

    if not db.query(SystemSetting).filter(SystemSetting.key == "retention_days").first():
        db.add(SystemSetting(key="retention_days", value=str(settings.default_retention_days), updated_by="system"))
        db.commit()

    if db.query(Activity).count() > 0:
        return False

    sdir = seed_dir or Path(settings.seed_dir)

    # 1. Departments
    if db.query(Department).count() == 0:
        for d in json.loads((sdir / "departments.json").read_text(encoding="utf-8")):
            db.add(Department(**d))

    # 2. Roles
    if db.query(Role).count() == 0:
        for r in json.loads((sdir / "roles.json").read_text(encoding="utf-8")):
            db.add(
                Role(
                    id=r["id"],
                    name=r["name"],
                    baseline_download_mb=r["baseline_download_mb"],
                    allowed_classifications=json.dumps(r["allowed_classifications"]),
                    description=r["description"],
                )
            )

    # 3. Employees
    if db.query(Employee).count() == 0:
        with (sdir / "employees.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(
                    Employee(
                        id=row["id"],
                        name=row["name"],
                        email=row["email"],
                        department_id=row["department_id"],
                        role_id=row["role_id"],
                        manager_id=row["manager_id"] or None,
                        groups=row["groups"],
                    )
                )

    # 4. DataAssets & AssetLocations
    if db.query(DataAsset).count() == 0:
        with (sdir / "data_assets.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(
                    DataAsset(
                        asset_id=row["asset_id"],
                        name=row["name"],
                        classification=row["classification"],
                        owner_id=row["owner_id"] or None,
                        custodian_id=row["custodian_id"] or None,
                        conflicting_owner_ids=row["conflicting_owner_ids"] or "[]",
                        sha256_hash=row["sha256_hash"],
                        location=row["location"],
                    )
                )
        db.flush()
        with (sdir / "asset_locations.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(
                    AssetLocation(
                        asset_id=row["asset_id"],
                        location_name=row["location_name"],
                        location_type=row["location_type"],
                        recorded_at=row["recorded_at"],
                        source_record_id=row["source_record_id"],
                    )
                )

    # 5. Vendors & VendorAccess
    if db.query(Vendor).count() == 0:
        for v in json.loads((sdir / "vendors.json").read_text(encoding="utf-8")):
            db.add(
                Vendor(
                    vendor_id=v["vendor_id"],
                    name=v["name"],
                    description=v.get("description", ""),
                    contract_start=v["contract_start"],
                    contract_end=v["contract_end"],
                    dsa_flag=bool(v["dsa_flag"]),
                    approved_destinations=json.dumps(v["approved_destinations"]),
                    extension_record=json.dumps(v["extension_record"]) if v["extension_record"] else None,
                )
            )
        db.flush()
        with (sdir / "vendor_access.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(
                    VendorAccess(
                        grant_id=row["grant_id"],
                        vendor_id=row["vendor_id"],
                        asset_workspace=row["asset_workspace"],
                        granted_on=row["granted_on"],
                        revoked_on=row["revoked_on"] or None,
                    )
                )

    # 6. Destinations
    if db.query(Destination).count() == 0:
        for d in json.loads((sdir / "destinations.json").read_text(encoding="utf-8")):
            db.add(Destination(**d))

    # 7. Policies & PolicyVersions
    if db.query(Policy).count() == 0:
        for p in json.loads((sdir / "policies.json").read_text(encoding="utf-8")):
            cond = json.dumps(p["condition_json"])
            db.add(
                Policy(
                    policy_id=p["policy_id"],
                    name=p["name"],
                    description=p["description"],
                    version=p["version"],
                    condition_json=cond,
                    severity=p["severity"],
                    outcome=p["outcome"],
                    enabled=bool(p["enabled"]),
                    department_scope=json.dumps(p.get("department_scope", [])),
                    asset_scope=json.dumps(p.get("asset_scope", [])),
                    endpoint_enforceable=bool(p.get("endpoint_enforceable", False)),
                    updated_by="system",
                )
            )
            db.add(
                PolicyVersion(
                    policy_id=p["policy_id"],
                    version=p["version"],
                    name=p["name"],
                    description=p["description"],
                    condition_json=cond,
                    severity=p["severity"],
                    outcome=p["outcome"],
                    enabled=bool(p["enabled"]),
                    department_scope=json.dumps(p.get("department_scope", [])),
                    asset_scope=json.dumps(p.get("asset_scope", [])),
                    endpoint_enforceable=bool(p.get("endpoint_enforceable", False)),
                    changed_by="system",
                    change_note="Initial seed policy load",
                )
            )

    # 8. Approvals
    if db.query(Approval).count() == 0:
        with (sdir / "approvals.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(
                    Approval(
                        approval_id=row["approval_id"],
                        scope=row["scope"],
                        valid_from=row["valid_from"],
                        valid_to=row["valid_to"],
                        approver=row["approver"],
                        reason=row["reason"],
                        status=row.get("status") or ("expired" if "EXPIRED" in row["reason"] else "active"),
                        evidence_refs=row.get("evidence_refs") or "[]",
                    )
                )

    db.commit()

    # 9. Activities (using safe CSV importer so raw and normalized tables stay cleanly separated)
    activities_bytes = (sdir / "activities.csv").read_bytes()
    parse_and_import_activities(
        db,
        content_bytes=activities_bytes,
        filename="activities.csv",
        imported_by="system",
        role="admin",
        allow_seed_ids=True,
        data_source="seed_demo",
    )
    return True
