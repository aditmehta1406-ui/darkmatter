"""Deterministic seed data generator for Project DARKMATTER.

Generates fictional corporate governance datasets in d:/DARKMATTER/seed:
- departments.json (6 departments)
- roles.json (8 roles)
- employees.csv (30 employees)
- data_assets.csv (25 assets: 2 missing owner, 1 conflicting owner)
- asset_locations.csv (multi-location presence for duplicate hash correlation)
- vendors.json (5 vendors; active, valid extension, expired without extension, missing DSA)
- vendor_access.csv (vendor grants & revocations)
- destinations.json (internal, approved cloud, approved vendor, approved AI, unapproved external AI, personal)
- policies.json (10 versioned starter policies P-001..P-010)
- approvals.csv (valid approvals, audit window approval, vendor extension, 2 expired approvals)
- activities.csv (EXACTLY 100 rows across 5 scenario classes & 3 mixed timestamp formats)
"""

import csv
import hashlib
import json
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate():
    # 1. Departments (6)
    departments = [
        {"id": "DEPT-FIN", "name": "Finance & Treasury", "head_employee_id": "EMP-001", "risk_tier": "high"},
        {"id": "DEPT-ENG", "name": "Platform Engineering", "head_employee_id": "EMP-006", "risk_tier": "high"},
        {"id": "DEPT-HR", "name": "People & HR", "head_employee_id": "EMP-012", "risk_tier": "high"},
        {"id": "DEPT-LEGAL", "name": "Legal & Compliance", "head_employee_id": "EMP-016", "risk_tier": "critical"},
        {"id": "DEPT-OPS", "name": "IT Operations & Security", "head_employee_id": "EMP-020", "risk_tier": "high"},
        {"id": "DEPT-SALES", "name": "Enterprise Sales", "head_employee_id": "EMP-025", "risk_tier": "medium"},
    ]
    (SEED_DIR / "departments.json").write_text(json.dumps(departments, indent=2), encoding="utf-8")

    # 2. Roles (8)
    roles = [
        {
            "id": "ROLE-FIN-ADMIN",
            "name": "Finance Administrator",
            "baseline_download_mb": 150,
            "allowed_classifications": ["Public", "Internal", "Confidential", "Restricted"],
            "description": "Manages ERP ledgers, statutory audit exports, and treasury schedules.",
        },
        {
            "id": "ROLE-FIN-ANALYST",
            "name": "Financial Analyst",
            "baseline_download_mb": 60,
            "allowed_classifications": ["Public", "Internal", "Confidential"],
            "description": "Prepares internal budgets and management forecasts.",
        },
        {
            "id": "ROLE-ENG-SWE",
            "name": "Software Engineer",
            "baseline_download_mb": 200,
            "allowed_classifications": ["Public", "Internal", "Confidential"],
            "description": "Builds and deploys application services and telemetry pipelines.",
        },
        {
            "id": "ROLE-ENG-SEC",
            "name": "Security Engineer",
            "baseline_download_mb": 250,
            "allowed_classifications": ["Public", "Internal", "Confidential", "Restricted"],
            "description": "Handles security telemetry, IAM audits, and incident forensics.",
        },
        {
            "id": "ROLE-HR-BP",
            "name": "HR Business Partner",
            "baseline_download_mb": 50,
            "allowed_classifications": ["Public", "Internal", "Confidential", "Restricted"],
            "description": "Manages employee records, payroll reviews, and compensation bands.",
        },
        {
            "id": "ROLE-LEGAL-COUNSEL",
            "name": "Legal Counsel",
            "baseline_download_mb": 100,
            "allowed_classifications": ["Public", "Internal", "Confidential", "Restricted"],
            "description": "Reviews vendor DPAs, regulatory filings, and litigation holds.",
        },
        {
            "id": "ROLE-OPS-ADMIN",
            "name": "IT Operations Admin",
            "baseline_download_mb": 300,
            "allowed_classifications": ["Public", "Internal", "Confidential"],
            "description": "Administers cloud storage, backups, and enterprise SaaS workspaces.",
        },
        {
            "id": "ROLE-SALES-AE",
            "name": "Account Executive",
            "baseline_download_mb": 40,
            "allowed_classifications": ["Public", "Internal"],
            "description": "Manages customer proposals and public marketing collateral.",
        },
    ]
    (SEED_DIR / "roles.json").write_text(json.dumps(roles, indent=2), encoding="utf-8")

    # 3. Employees (30)
    employees_spec = [
        ("EMP-001", "Aarav Mehta", "DEPT-FIN", "ROLE-FIN-ADMIN", "", ["finance-core", "audit-liaison"]),
        ("EMP-002", "Clara Lindqvist", "DEPT-FIN", "ROLE-FIN-ADMIN", "EMP-001", ["finance-core", "erp-admins"]),
        ("EMP-003", "Devon Brooks", "DEPT-FIN", "ROLE-FIN-ANALYST", "EMP-001", ["finance-core"]),
        ("EMP-004", "Nadia Kowalski", "DEPT-FIN", "ROLE-FIN-ANALYST", "EMP-001", ["finance-core", "fp-and-a"]),
        ("EMP-005", "Rohan Kulkarni", "DEPT-FIN", "ROLE-FIN-ANALYST", "EMP-001", ["finance-core"]),
        ("EMP-006", "Elena Rostova", "DEPT-ENG", "ROLE-ENG-SEC", "", ["sec-ops", "cloud-review"]),
        ("EMP-007", "Marcus Vance", "DEPT-ENG", "ROLE-ENG-SWE", "EMP-006", ["backend-devs"]),
        ("EMP-008", "Sora Takahashi", "DEPT-ENG", "ROLE-ENG-SWE", "EMP-006", ["backend-devs", "data-platform"]),
        ("EMP-009", "Liam O'Connor", "DEPT-ENG", "ROLE-ENG-SWE", "EMP-006", ["frontend-devs"]),
        ("EMP-010", "Priya Nair", "DEPT-ENG", "ROLE-ENG-SEC", "EMP-006", ["sec-ops", "dlp-reviewers"]),
        ("EMP-011", "Tariq Al-Mansoor", "DEPT-ENG", "ROLE-ENG-SWE", "EMP-006", ["ml-sandbox"]),
        ("EMP-012", "Hannah Sterling", "DEPT-HR", "ROLE-HR-BP", "", ["hr-leadership", "payroll-approvers"]),
        ("EMP-013", "Mateo Silva", "DEPT-HR", "ROLE-HR-BP", "EMP-012", ["hr-ops"]),
        ("EMP-014", "Grace Chen", "DEPT-HR", "ROLE-HR-BP", "EMP-012", ["hr-ops", "talent-acquisition"]),
        ("EMP-015", "Owen Gallagher", "DEPT-HR", "ROLE-HR-BP", "EMP-012", ["hr-ops"]),
        ("EMP-016", "Vikram Malhotra", "DEPT-LEGAL", "ROLE-LEGAL-COUNSEL", "", ["legal-counsel", "privacy-board"]),
        ("EMP-017", "Camille Laurent", "DEPT-LEGAL", "ROLE-LEGAL-COUNSEL", "EMP-016", ["legal-counsel", "vendor-contracts"]),
        ("EMP-018", "Noah Zimmerman", "DEPT-LEGAL", "ROLE-LEGAL-COUNSEL", "EMP-016", ["legal-counsel"]),
        ("EMP-019", "Zara Mensah", "DEPT-LEGAL", "ROLE-LEGAL-COUNSEL", "EMP-016", ["privacy-board"]),
        ("EMP-020", "Samuel Park", "DEPT-OPS", "ROLE-OPS-ADMIN", "", ["it-admins", "cloud-storage"]),
        ("EMP-021", "Chloe Bennett", "DEPT-OPS", "ROLE-OPS-ADMIN", "EMP-020", ["it-admins", "backup-ops"]),
        ("EMP-022", "Isaac Mensah", "DEPT-OPS", "ROLE-OPS-ADMIN", "EMP-020", ["it-admins"]),
        ("EMP-023", "Kira Novak", "DEPT-OPS", "ROLE-ENG-SEC", "EMP-020", ["sec-ops", "it-admins"]),
        ("EMP-024", "Jonas Becker", "DEPT-OPS", "ROLE-OPS-ADMIN", "EMP-020", ["cloud-storage"]),
        ("EMP-025", "Maya Lin", "DEPT-SALES", "ROLE-SALES-AE", "", ["sales-leadership"]),
        ("EMP-026", "Lucas Moreau", "DEPT-SALES", "ROLE-SALES-AE", "EMP-025", ["enterprise-sales"]),
        ("EMP-027", "Fatima Zahra", "DEPT-SALES", "ROLE-SALES-AE", "EMP-025", ["enterprise-sales"]),
        ("EMP-028", "Ethan Caldwell", "DEPT-SALES", "ROLE-SALES-AE", "EMP-025", ["enterprise-sales"]),
        ("EMP-029", "Yuna Kim", "DEPT-SALES", "ROLE-SALES-AE", "EMP-025", ["partnerships"]),
        ("EMP-030", "Diego Morales", "DEPT-SALES", "ROLE-SALES-AE", "EMP-025", ["enterprise-sales"]),
    ]
    with (SEED_DIR / "employees.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "email", "department_id", "role_id", "manager_id", "groups"])
        for emp_id, name, dept_id, role_id, mgr, groups in employees_spec:
            slug = name.lower().replace(" ", ".").replace("'", "")
            w.writerow([emp_id, name, f"{slug}@darkmatter-lab.example", dept_id, role_id, mgr, json.dumps(groups)])

    # 4. Data Assets (25) - 2 missing owner (ASSET-023, ASSET-024), 1 conflicting owner (ASSET-025)
    assets_spec = [
        ("ASSET-001", "FY26_Q4_Statutory_Ledger.xlsx", "Restricted", "EMP-001", "EMP-002", "[]", "SharePoint-Finance"),
        ("ASSET-002", "Board_Audit_Workpapers_2026.pdf", "Restricted", "EMP-001", "EMP-002", "[]", "SharePoint-Finance"),
        ("ASSET-003", "Customer_PII_Billing_Export.csv", "Restricted", "EMP-003", "EMP-001", "[]", "AWS-S3-Finance-Vault"),
        ("ASSET-004", "Vendor_Tax_Compliance_Pack.zip", "Confidential", "EMP-002", "EMP-021", "[]", "SharePoint-Vendor-Bridge"),
        ("ASSET-005", "Treasury_Cashflow_Forecast.xlsx", "Confidential", "EMP-004", "EMP-001", "[]", "SharePoint-Finance"),
        ("ASSET-006", "Core_Auth_KeyRotation_Runbook.md", "Restricted", "EMP-006", "EMP-010", "[]", "Git-Internal-Sec"),
        ("ASSET-007", "Production_Telemetry_Schema.json", "Internal", "EMP-008", "EMP-006", "[]", "Git-Internal-Platform"),
        ("ASSET-008", "Cloud_Architecture_Blueprint.pdf", "Confidential", "EMP-007", "EMP-020", "[]", "SharePoint-Vendor-Bridge"),
        ("ASSET-009", "API_Gateway_Config_Prod.yaml", "Confidential", "EMP-008", "EMP-020", "[]", "Git-Internal-Platform"),
        ("ASSET-010", "Product_Release_Notes_v4.md", "Public", "EMP-009", "EMP-009", "[]", "Public-Docs-Portal"),
        ("ASSET-011", "Global_Payroll_Register_Nov26.csv", "Restricted", "EMP-012", "EMP-013", "[]", "HRIS-Vault"),
        ("ASSET-012", "Employee_Benefits_Schedule_2026.pdf", "Confidential", "EMP-013", "EMP-012", "[]", "SharePoint-Vendor-Bridge"),
        ("ASSET-013", "Compensation_Bands_Executive.xlsx", "Restricted", "EMP-012", "EMP-012", "[]", "HRIS-Vault"),
        ("ASSET-014", "Public_Careers_Brochure_2026.pdf", "Public", "EMP-014", "EMP-014", "[]", "Public-Docs-Portal"),
        ("ASSET-015", "Master_Vendor_DPA_Templates.docx", "Confidential", "EMP-016", "EMP-017", "[]", "Legal-DMS"),
        ("ASSET-016", "Merger_Due_Diligence_Dossier.pdf", "Restricted", "EMP-016", "EMP-018", "[]", "Legal-DMS-Restricted"),
        ("ASSET-017", "Privacy_Notice_External_2026.html", "Public", "EMP-019", "EMP-016", "[]", "Public-Docs-Portal"),
        # Duplicate exposure assets (ASSET-018, ASSET-019, ASSET-020 present in >2 locations)
        ("ASSET-018", "M_and_A_Term_Sheet_Draft.pdf", "Restricted", "EMP-016", "EMP-017", "[]", "Legal-DMS-Restricted"),
        ("ASSET-019", "Enterprise_Customer_Contract_List.csv", "Confidential", "EMP-025", "EMP-020", "[]", "CRM-Vault"),
        ("ASSET-020", "IAM_Privileged_Accounts_Snapshot.json", "Restricted", "EMP-010", "EMP-020", "[]", "SecOps-Vault"),
        ("ASSET-021", "Enterprise_Pitch_Deck_2026.pptx", "Public", "EMP-025", "EMP-026", "[]", "Public-Docs-Portal"),
        ("ASSET-022", "Partner_Onboarding_Checklist.docx", "Internal", "EMP-029", "EMP-025", "[]", "SharePoint-Sales"),
        # 2 missing-owner assets
        ("ASSET-023", "Legacy_DB_Dump_Archive_2024.sql", "Confidential", "", "EMP-021", "[]", "AWS-S3-Staging"),
        ("ASSET-024", "Unclassified_Partner_Export_99.csv", "Restricted", "", "", "[]", "SharePoint-Temp"),
        # 1 conflicting-owner asset
        ("ASSET-025", "CrossDept_Revenue_Model_2026.xlsx", "Confidential", "EMP-005", "EMP-020", '["EMP-005", "EMP-026"]', "SharePoint-Finance"),
    ]
    with (SEED_DIR / "data_assets.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["asset_id", "name", "classification", "owner_id", "custodian_id", "conflicting_owner_ids", "sha256_hash", "location"])
        for aid, name, cls, own, cust, conf, loc in assets_spec:
            w.writerow([aid, name, cls, own, cust, conf, sha256(f"{aid}:{name}"), loc])

    # Asset locations (>2 locations for ASSET-018, ASSET-019, ASSET-020)
    asset_locations = [
        ("ASSET-018", "Legal-DMS-Restricted", "internal", "2026-10-01T09:00:00Z", "LOC-001"),
        ("ASSET-018", "AWS-S3-Staging", "cloud", "2026-10-15T11:30:00Z", "LOC-002"),
        ("ASSET-018", "Box-External-Share", "cloud", "2026-11-02T16:10:00Z", "LOC-003"),
        ("ASSET-018", "Laptop-Sync-EMP017", "endpoint", "2026-11-05T08:45:00Z", "LOC-004"),
        ("ASSET-019", "CRM-Vault", "internal", "2026-10-04T10:00:00Z", "LOC-005"),
        ("ASSET-019", "SharePoint-Sales", "internal", "2026-10-20T14:20:00Z", "LOC-006"),
        ("ASSET-019", "GDrive-Partner-Staging", "cloud", "2026-11-03T12:00:00Z", "LOC-007"),
        ("ASSET-020", "SecOps-Vault", "internal", "2026-09-15T07:00:00Z", "LOC-008"),
        ("ASSET-020", "AWS-S3-Backup-Mirror", "cloud", "2026-10-18T19:00:00Z", "LOC-009"),
        ("ASSET-020", "Endpoint-Cache-OPS021", "endpoint", "2026-11-01T21:15:00Z", "LOC-010"),
        ("ASSET-001", "SharePoint-Finance", "internal", "2026-10-01T08:00:00Z", "LOC-011"),
        ("ASSET-004", "SharePoint-Vendor-Bridge", "internal", "2026-10-01T08:00:00Z", "LOC-012"),
    ]
    with (SEED_DIR / "asset_locations.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["asset_id", "location_name", "location_type", "recorded_at", "source_record_id"])
        for row in asset_locations:
            w.writerow(row)

    # 5. Vendors (5)
    vendors = [
        {
            "vendor_id": "VND-001",
            "name": "Aegis Audit Partners LLP",
            "contract_start": "2026-01-01",
            "contract_end": "2027-06-30",
            "dsa_flag": True,
            "approved_destinations": ["DEST-VND-001"],
            "extension_record": None,
        },
        {
            "vendor_id": "VND-002",
            "name": "Boreal Cloud Architecture Ltd",
            "contract_start": "2025-06-01",
            "contract_end": "2026-09-30",
            "dsa_flag": True,
            "approved_destinations": ["DEST-VND-002"],
            "extension_record": {
                "extended_until": "2027-03-31",
                "approval_id": "APP-EXT-002",
                "approved_by": "EMP-016",
                "reason": "Cloud migration Phase 2 addendum executed",
            },
        },
        {
            "vendor_id": "VND-003",
            "name": "Cygnus Payroll Processors",
            "contract_start": "2025-01-01",
            "contract_end": "2026-08-31",
            "dsa_flag": True,
            "approved_destinations": ["DEST-VND-003"],
            "extension_record": None,
        },
        {
            "vendor_id": "VND-004",
            "name": "Delta Logistics Systems",
            "contract_start": "2025-03-01",
            "contract_end": "2026-07-15",
            "dsa_flag": False,
            "approved_destinations": ["DEST-VND-004"],
            "extension_record": None,
        },
        {
            "vendor_id": "VND-005",
            "name": "Helios eDiscovery Services",
            "contract_start": "2026-02-01",
            "contract_end": "2027-02-01",
            "dsa_flag": False,
            "approved_destinations": ["DEST-VND-005"],
            "extension_record": None,
        },
    ]
    (SEED_DIR / "vendors.json").write_text(json.dumps(vendors, indent=2), encoding="utf-8")

    # Vendor Access grants
    vendor_access = [
        ("GRANT-001", "VND-001", "SharePoint-Vendor-Bridge", "2026-01-15", ""),
        ("GRANT-002", "VND-002", "SharePoint-Vendor-Bridge", "2025-06-15", ""),
        ("GRANT-003", "VND-003", "SharePoint-Vendor-Bridge", "2025-02-01", ""),   # stale unrevoked grant!
        ("GRANT-004", "VND-004", "AWS-S3-Staging", "2025-03-15", ""),             # stale unrevoked grant!
        ("GRANT-005", "VND-005", "Legal-DMS", "2026-02-10", ""),
    ]
    with (SEED_DIR / "vendor_access.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["grant_id", "vendor_id", "asset_workspace", "granted_on", "revoked_on"])
        for row in vendor_access:
            w.writerow(row)

    # 6. Destinations
    destinations = [
        {"dest_id": "DEST-INT-ERP", "name": "SAP Internal Ledger", "type": "internal", "category": "internal_system", "approved": True},
        {"dest_id": "DEST-INT-SHAREPOINT", "name": "Corporate SharePoint", "type": "internal", "category": "internal_system", "approved": True},
        {"dest_id": "DEST-INT-GIT", "name": "Enterprise GitLab", "type": "internal", "category": "internal_system", "approved": True},
        {"dest_id": "DEST-INT-HRIS", "name": "Workday HRIS Vault", "type": "internal", "category": "internal_system", "approved": True},
        {"dest_id": "DEST-CLD-S3PROD", "name": "AWS S3 Prod Encrypted", "type": "cloud", "category": "approved_cloud", "approved": True},
        {"dest_id": "DEST-CLD-BOX", "name": "Enterprise Box Vault", "type": "cloud", "category": "approved_cloud", "approved": True},
        {"dest_id": "DEST-VND-001", "name": "Aegis Audit Workspace", "type": "vendor", "category": "approved_vendor_workspace", "approved": True},
        {"dest_id": "DEST-VND-002", "name": "Boreal Cloud Workspace", "type": "vendor", "category": "approved_vendor_workspace", "approved": True},
        {"dest_id": "DEST-VND-003", "name": "Cygnus Payroll Portal", "type": "vendor", "category": "approved_vendor_workspace", "approved": True},
        {"dest_id": "DEST-VND-004", "name": "Delta Logistics Portal", "type": "vendor", "category": "approved_vendor_workspace", "approved": False},
        {"dest_id": "DEST-VND-005", "name": "Helios Review Workspace", "type": "vendor", "category": "approved_vendor_workspace", "approved": True},
        {"dest_id": "DEST-AI-ENTGPT", "name": "Enterprise NovaAI (Approved)", "type": "AI", "category": "approved_enterprise_ai", "approved": True},
        {"dest_id": "DEST-AI-SHADOW1", "name": "PromptGenie Cloud AI", "type": "AI", "category": "unapproved_external_ai", "approved": False},
        {"dest_id": "DEST-AI-SHADOW2", "name": "SynthMind Assistant", "type": "AI", "category": "unapproved_external_ai", "approved": False},
        {"dest_id": "DEST-AI-SHADOW3", "name": "QuickSummaryBot.io", "type": "AI", "category": "unapproved_external_ai", "approved": False},
        {"dest_id": "DEST-PER-GMAIL", "name": "Personal Webmail (External)", "type": "personal", "category": "personal_email", "approved": False},
        {"dest_id": "DEST-PER-DROPBOX", "name": "Personal Cloud Drive", "type": "personal", "category": "personal_cloud", "approved": False},
    ]
    (SEED_DIR / "destinations.json").write_text(json.dumps(destinations, indent=2), encoding="utf-8")

    # 7. Policies (>=10 versioned rules P-001..P-010)
    policies = [
        {
            "policy_id": "P-001",
            "name": "Shadow AI Restricted/Confidential Upload Prohibition",
            "description": "Restricted or Confidential data uploaded or prompted to an unapproved AI service is a likely violation.",
            "version": 1,
            "severity": "critical",
            "outcome": "likely_violation",
            "enabled": True,
            "condition_json": {
                "rule_type": "shadow_ai_upload",
                "classifications": ["Restricted", "Confidential"],
                "destination_type": "AI",
                "destination_approved": False,
                "actions": ["upload", "share", "transfer", "sync", "prompt"],
            },
        },
        {
            "policy_id": "P-002",
            "name": "Third-Party Vendor Sharing Contract & DSA Gate",
            "description": "Sharing with a vendor requires an active contract (or valid extension), signed DSA flag, and approved vendor destination.",
            "version": 1,
            "severity": "high",
            "outcome": "likely_violation",
            "enabled": True,
            "condition_json": {
                "rule_type": "vendor_sharing_requirements",
                "require_valid_contract": True,
                "require_dsa": True,
                "require_approved_destination": True,
            },
        },
        {
            "policy_id": "P-003",
            "name": "Vendor Lifecycle Gap / Post-Contract Access",
            "description": "Vendor access or transfer after contract end date without an active extension or revocation proof is a likely violation.",
            "version": 1,
            "severity": "high",
            "outcome": "likely_violation",
            "enabled": True,
            "condition_json": {
                "rule_type": "vendor_after_contract_end",
                "allow_valid_extension": True,
            },
        },
        {
            "policy_id": "P-004",
            "name": "Bulk Download Above Role Baseline",
            "description": "Download or transfer exceeding the actor role baseline MB requires an approval record or approved audit window.",
            "version": 1,
            "severity": "medium",
            "outcome": "needs_review",
            "enabled": True,
            "condition_json": {
                "rule_type": "bulk_download_baseline",
                "actions": ["download", "copy", "transfer"],
                "multiplier": 1.0,
            },
        },
        {
            "policy_id": "P-005",
            "name": "Unapproved External Sharing of Sensitive Data",
            "description": "External sharing/transfer of Restricted or Confidential data to non-AI personal/unapproved destinations without a valid approval ID is a likely violation.",
            "version": 1,
            "severity": "high",
            "outcome": "likely_violation",
            "enabled": True,
            "condition_json": {
                "rule_type": "external_unapproved_sharing",
                "classifications": ["Restricted", "Confidential"],
                "exclude_destination_types": ["AI"],
                "require_approved_destination": True,
            },
        },
        {
            "policy_id": "P-006",
            "name": "Role Classification Entitlement Mismatch",
            "description": "Actor role is not authorized for the asset classification level.",
            "version": 1,
            "severity": "medium",
            "outcome": "needs_review",
            "enabled": True,
            "condition_json": {
                "rule_type": "role_classification_mismatch",
            },
        },
        {
            "policy_id": "P-007",
            "name": "Expired Approval Invalidation",
            "description": "An approval whose valid_to timestamp precedes the activity timestamp is treated as no approval.",
            "version": 1,
            "severity": "high",
            "outcome": "needs_review",
            "enabled": True,
            "condition_json": {
                "rule_type": "expired_approval_check",
            },
        },
        {
            "policy_id": "P-008",
            "name": "Unresolved Asset Ownership Policy",
            "description": "When asset owner is missing or conflicting across catalog sources, label 'Unresolved' and never invent an owner.",
            "version": 1,
            "severity": "medium",
            "outcome": "insufficient_evidence",
            "enabled": True,
            "condition_json": {
                "rule_type": "unresolved_ownership",
            },
        },
        {
            "policy_id": "P-009",
            "name": "Public Data Open Distribution",
            "description": "Public classification data transfers to any destination are permitted unless fields are missing.",
            "version": 1,
            "severity": "low",
            "outcome": "permitted",
            "enabled": True,
            "condition_json": {
                "rule_type": "public_data_permitted",
                "classification": "Public",
            },
        },
        {
            "policy_id": "P-010",
            "name": "Duplicate Asset Hash Multi-Location Correlation",
            "description": "Same asset SHA-256 hash recorded in more than 2 storage locations requires correlation and review.",
            "version": 1,
            "severity": "medium",
            "outcome": "needs_review",
            "enabled": True,
            "condition_json": {
                "rule_type": "duplicate_hash_locations",
                "min_locations": 3,
            },
        },
    ]
    (SEED_DIR / "policies.json").write_text(json.dumps(policies, indent=2), encoding="utf-8")

    # 8. Approvals (valid + audit window + vendor extension + 2 expired)
    approvals = [
        ("APP-001", {"department_id": "DEPT-FIN", "destination": "DEST-VND-001", "classifications": ["Confidential", "Restricted"]}, "2026-01-01T00:00:00Z", "2027-06-30T23:59:59Z", "EMP-016", "Annual External Statutory Audit Data Exchange"),
        ("APP-002", {"department_id": "DEPT-ENG", "destination": "DEST-VND-002", "classifications": ["Confidential", "Internal"]}, "2025-06-01T00:00:00Z", "2027-03-31T23:59:59Z", "EMP-016", "Boreal Cloud Architecture Migration Support"),
        ("APP-003", {"department_id": "DEPT-ENG", "destination": "DEST-AI-ENTGPT", "classifications": ["Internal", "Confidential"]}, "2026-03-01T00:00:00Z", "2027-03-01T23:59:59Z", "EMP-006", "Enterprise NovaAI Approved Sandbox Usage"),
        ("APP-004", {"department_id": "DEPT-FIN", "destination": "DEST-INT-ERP", "classifications": ["Restricted", "Confidential", "Internal"]}, "2026-01-01T00:00:00Z", "2027-12-31T23:59:59Z", "EMP-001", "Routine ERP Ledger Sync"),
        ("APP-005", {"department_id": "DEPT-HR", "destination": "DEST-INT-HRIS", "classifications": ["Restricted", "Confidential"]}, "2026-01-01T00:00:00Z", "2027-12-31T23:59:59Z", "EMP-012", "Monthly Payroll Processing"),
        ("APP-006", {"department_id": "DEPT-LEGAL", "destination": "DEST-CLD-BOX", "classifications": ["Restricted", "Confidential"]}, "2026-02-01T00:00:00Z", "2027-06-01T23:59:59Z", "EMP-016", "Encrypted Legal Counsel Deal Room"),
        ("APP-007", {"department_id": "DEPT-OPS", "destination": "DEST-CLD-S3PROD", "classifications": ["Confidential", "Internal"]}, "2026-01-01T00:00:00Z", "2027-12-31T23:59:59Z", "EMP-020", "Production Backup Replication"),
        ("APP-008", {"department_id": "DEPT-ENG", "destination": "DEST-INT-GIT", "classifications": ["Restricted", "Confidential", "Internal"]}, "2026-01-01T00:00:00Z", "2027-12-31T23:59:59Z", "EMP-006", "Internal Source & Runbook Repository"),
        ("APP-AUDIT-FIN", {"audit_window": True, "department_id": "DEPT-FIN", "role_id": "ROLE-FIN-ADMIN", "actions": ["access", "download", "transfer"]}, "2026-11-01T00:00:00Z", "2026-11-30T23:59:59Z", "EMP-016", "Q4 Statutory Financial Audit Window"),
        ("APP-EXT-002", {"vendor_id": "VND-002", "destination": "DEST-VND-002", "classifications": ["Confidential", "Internal"]}, "2026-09-30T00:00:00Z", "2027-03-31T23:59:59Z", "EMP-016", "Contract Extension Addendum for Boreal Cloud"),
        # 2 expired approvals
        ("APP-EXP-001", {"department_id": "DEPT-SALES", "destination": "DEST-PER-DROPBOX", "classifications": ["Confidential"]}, "2026-01-01T00:00:00Z", "2026-06-30T23:59:59Z", "EMP-025", "Temporary Q2 Partner Campaign Window (EXPIRED)"),
        ("APP-EXP-002", {"department_id": "DEPT-ENG", "destination": "DEST-PER-GMAIL", "classifications": ["Confidential", "Restricted"]}, "2026-02-01T00:00:00Z", "2026-08-15T23:59:59Z", "EMP-006", "Legacy Vendor Migration Exception (EXPIRED)"),
    ]
    with (SEED_DIR / "approvals.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["approval_id", "scope", "valid_from", "valid_to", "approver", "reason"])
        for aid, scope, vf, vt, appr, reason in approvals:
            w.writerow([aid, json.dumps(scope), vf, vt, appr, reason])

    # 9. Activities (EXACTLY 100 rows)
    # Timestamp helper cycling through 3 mixed formats (ISO-8601, US slash, DD-MMM-YYYY)
    def fmt_ts(day: int, hour: int, minute: int, fmt_idx: int) -> str:
        if fmt_idx % 3 == 0:
            return f"2026-11-{day:02d}T{hour:02d}:{minute:02d}:00Z"
        elif fmt_idx % 3 == 1:
            ampm = "AM" if hour < 12 else "PM"
            h12 = hour if 1 <= hour <= 12 else (12 if hour == 0 else hour - 12)
            return f"11/{day:02d}/2026 {h12:02d}:{minute:02d} {ampm}"
        else:
            return f"{day:02d}-Nov-2026 {hour:02d}:{minute:02d}:00"

    rows = []
    act_num = 1

    def add_row(actor_id, action, asset_id, source, destination, size_bytes, approval_ref, purpose, day, hour, minute):
        nonlocal act_num
        aid = f"ACT-{act_num:03d}"
        ts_raw = fmt_ts(day, hour, minute, act_num)
        payload = {
            "activity_id": aid,
            "timestamp": ts_raw,
            "actor_id": actor_id,
            "action": action,
            "asset_id": asset_id,
            "source": source,
            "destination": destination,
            "bytes": size_bytes,
            "approval_ref": approval_ref,
            "business_purpose": purpose,
        }
        rows.append([
            aid,
            ts_raw,
            actor_id,
            action,
            asset_id,
            source,
            destination,
            size_bytes,
            approval_ref,
            purpose,
            json.dumps(payload),
        ])
        act_num += 1

    # --- Class A: 40 Legitimate / Approved ---
    # Include:
    # - 10 Finance / Legal / HR internal & approved vendor shares (incl. VND-001 active, VND-002 valid extension!)
    # - 10 Engineering internal / approved cloud / approved enterprise AI
    # - 10 Public data transfers to various destinations (P-009)
    # - 10 Ops / Sales routine internal transfers with valid approvals
    legit_templates = [
        ("EMP-001", "share", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-VND-001", 12_000_000, "APP-001", "Statutory audit pack shared with Aegis Audit Partners"),
        ("EMP-002", "transfer", "ASSET-001", "SharePoint-Finance", "DEST-INT-ERP", 18_500_000, "APP-004", "Monthly ledger close reconciliation"),
        ("EMP-007", "share", "ASSET-008", "SharePoint-Vendor-Bridge", "DEST-VND-002", 9_400_000, "APP-EXT-002", "Architecture blueprint shared with Boreal under valid extension"),
        ("VND-002", "access", "ASSET-008", "SharePoint-Vendor-Bridge", "DEST-VND-002", 4_200_000, "APP-EXT-002", "Boreal Cloud reading migration blueprint during extended contract"),
        ("EMP-008", "upload", "ASSET-009", "Git-Internal-Platform", "DEST-AI-ENTGPT", 1_500_000, "APP-003", "Approved Enterprise NovaAI API config review"),
        ("EMP-012", "sync", "ASSET-011", "HRIS-Vault", "DEST-INT-HRIS", 8_200_000, "APP-005", "Monthly payroll batch synchronization"),
        ("EMP-016", "share", "ASSET-016", "Legal-DMS-Restricted", "DEST-CLD-BOX", 24_000_000, "APP-006", "Encrypted M&A deal room synchronization"),
        ("EMP-020", "copy", "ASSET-007", "Git-Internal-Platform", "DEST-CLD-S3PROD", 35_000_000, "APP-007", "Scheduled production backup copy"),
        ("EMP-010", "access", "ASSET-006", "Git-Internal-Sec", "DEST-INT-GIT", 2_100_000, "APP-008", "Key rotation runbook verification"),
        ("EMP-026", "share", "ASSET-010", "Public-Docs-Portal", "DEST-PER-GMAIL", 1_200_000, "", "Sending public release notes to prospective client"),
    ]
    for i in range(40):
        base = legit_templates[i % len(legit_templates)]
        # Vary employees/assets slightly for realistic diversity while keeping valid approvals/public status
        day = 2 + (i % 18)
        hour = 9 + (i % 8)
        minute = (i * 7) % 60
        if i >= 10 and i < 20:
            # Public assets (P-009)
            pub_assets = ["ASSET-010", "ASSET-014", "ASSET-017", "ASSET-021"]
            emps = ["EMP-025", "EMP-026", "EMP-027", "EMP-028", "EMP-029", "EMP-030", "EMP-009", "EMP-014", "EMP-019", "EMP-022"]
            dests = ["DEST-INT-SHAREPOINT", "DEST-CLD-BOX", "DEST-AI-ENTGPT", "DEST-PER-GMAIL", "DEST-AI-SHADOW1"]
            add_row(emps[i - 10], "share", pub_assets[i % 4], "Public-Docs-Portal", dests[i % 5], 1_000_000 + i * 50_000, "", "Distributing approved public marketing/docs material", day, hour, minute)
        elif i >= 20 and i < 30:
            # Valid internal/approved transfers
            pairs = [
                ("EMP-003", "access", "ASSET-005", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 5_000_000, "APP-004"),
                ("EMP-004", "download", "ASSET-005", "SharePoint-Finance", "DEST-INT-ERP", 12_000_000, "APP-004"),
                ("EMP-007", "copy", "ASSET-007", "Git-Internal-Platform", "DEST-INT-GIT", 15_000_000, "APP-008"),
                ("EMP-008", "transfer", "ASSET-009", "Git-Internal-Platform", "DEST-CLD-S3PROD", 22_000_000, "APP-007"),
                ("EMP-013", "access", "ASSET-012", "SharePoint-Vendor-Bridge", "DEST-INT-HRIS", 4_500_000, "APP-005"),
                ("EMP-014", "download", "ASSET-012", "SharePoint-Vendor-Bridge", "DEST-INT-HRIS", 6_100_000, "APP-005"),
                ("EMP-017", "share", "ASSET-015", "Legal-DMS", "DEST-CLD-BOX", 14_000_000, "APP-006"),
                ("EMP-018", "access", "ASSET-015", "Legal-DMS", "DEST-INT-SHAREPOINT", 3_200_000, "APP-006"),
                ("EMP-021", "sync", "ASSET-022", "SharePoint-Sales", "DEST-CLD-S3PROD", 19_000_000, "APP-007"),
                ("EMP-022", "copy", "ASSET-022", "SharePoint-Sales", "DEST-INT-SHAREPOINT", 7_800_000, "APP-007"),
            ]
            p = pairs[i - 20]
            add_row(p[0], p[1], p[2], p[3], p[4], p[5], p[6], "Routine authorized departmental workflow", day, hour, minute)
        elif i >= 30:
            # More valid approved vendor/enterprise AI/audit actions
            pairs = [
                ("VND-001", "access", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-VND-001", 8_500_000, "APP-001"),
                ("EMP-001", "share", "ASSET-002", "SharePoint-Finance", "DEST-VND-001", 11_000_000, "APP-001"),
                ("VND-002", "download", "ASSET-008", "SharePoint-Vendor-Bridge", "DEST-VND-002", 6_500_000, "APP-EXT-002"),
                ("EMP-006", "upload", "ASSET-006", "Git-Internal-Sec", "DEST-INT-GIT", 1_800_000, "APP-008"),
                ("EMP-010", "prompt", "ASSET-009", "Git-Internal-Platform", "DEST-AI-ENTGPT", 2_400_000, "APP-003"),
                ("EMP-016", "share", "ASSET-015", "Legal-DMS", "DEST-VND-001", 9_100_000, "APP-001"),
                ("EMP-020", "transfer", "ASSET-007", "Git-Internal-Platform", "DEST-CLD-S3PROD", 42_000_000, "APP-007"),
                ("EMP-023", "access", "ASSET-006", "Git-Internal-Sec", "DEST-INT-GIT", 3_100_000, "APP-008"),
                ("EMP-015", "access", "ASSET-013", "HRIS-Vault", "DEST-INT-HRIS", 4_900_000, "APP-005"),
                ("EMP-029", "share", "ASSET-022", "SharePoint-Sales", "DEST-INT-SHAREPOINT", 2_200_000, "APP-007"),
            ]
            p = pairs[i - 30]
            add_row(p[0], p[1], p[2], p[3], p[4], p[5], p[6], "Approved operational activity with active agreement", day, hour, minute)
        else:
            add_row(*base, day, hour, minute)

    # --- Class B: 25 Clear Policy Violations ---
    # 10 Shadow-AI uploads and prompts (P-001)
    shadow_ai_cases = [
        ("EMP-003", "upload", "ASSET-003", "AWS-S3-Finance-Vault", "DEST-AI-SHADOW1", 14_500_000, "", "Summarising customer billing CSV in PromptGenie Cloud AI"),
        ("EMP-005", "prompt", "ASSET-005", "SharePoint-Finance", "DEST-AI-SHADOW2", 8_900_000, "", "Generating cashflow slides with SynthMind Assistant"),
        ("EMP-007", "prompt", "ASSET-006", "Git-Internal-Sec", "DEST-AI-SHADOW1", 3_200_000, "", "Debugging key rotation script via external PromptGenie"),
        ("EMP-011", "prompt", "ASSET-009", "Git-Internal-Platform", "DEST-AI-SHADOW3", 5_400_000, "", "Checking YAML gateway config in QuickSummaryBot.io"),
        ("EMP-013", "upload", "ASSET-011", "HRIS-Vault", "DEST-AI-SHADOW2", 11_200_000, "", "Analyzing payroll spreadsheet in SynthMind Assistant"),
        ("EMP-014", "prompt", "ASSET-013", "HRIS-Vault", "DEST-AI-SHADOW3", 6_700_000, "", "Drafting executive comp memo using QuickSummaryBot.io"),
        ("EMP-017", "upload", "ASSET-015", "Legal-DMS", "DEST-AI-SHADOW1", 16_000_000, "", "Reviewing vendor DPA clauses in PromptGenie Cloud AI"),
        ("EMP-018", "prompt", "ASSET-016", "Legal-DMS-Restricted", "DEST-AI-SHADOW2", 29_000_000, "", "Summarizing M&A dossier via SynthMind Assistant"),
        ("EMP-026", "prompt", "ASSET-003", "AWS-S3-Finance-Vault", "DEST-AI-SHADOW3", 9_800_000, "", "Extracting top customer accounts in QuickSummaryBot.io"),
        ("EMP-028", "upload", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-AI-SHADOW1", 7_400_000, "", "Formatting vendor tax pack in PromptGenie Cloud AI"),
    ]
    for idx, c in enumerate(shadow_ai_cases):
        add_row(*c, 3 + idx, 10 + (idx % 7), 15 + idx * 3)

    # 8 Unauthorised sharing / risky downloads (including 2 using expired approvals APP-EXP-001, APP-EXP-002!)
    unauth_cases = [
        ("EMP-027", "share", "ASSET-005", "SharePoint-Finance", "DEST-PER-DROPBOX", 18_000_000, "APP-EXP-001", "Exported cashflow forecast to personal Dropbox using expired Q2 approval"),
        ("EMP-009", "share", "ASSET-006", "Git-Internal-Sec", "DEST-PER-GMAIL", 4_600_000, "APP-EXP-002", "Sent key rotation runbook to personal Gmail citing expired exception"),
        ("EMP-028", "share", "ASSET-003", "AWS-S3-Finance-Vault", "DEST-PER-GMAIL", 22_000_000, "", "Emailed customer PII billing export to personal webmail"),
        ("EMP-004", "transfer", "ASSET-001", "SharePoint-Finance", "DEST-PER-DROPBOX", 31_000_000, "", "Synced statutory ledger to personal cloud drive"),
        ("EMP-015", "share", "ASSET-011", "HRIS-Vault", "DEST-PER-GMAIL", 12_500_000, "", "Forwarded payroll register to external personal mailbox"),
        ("EMP-018", "share", "ASSET-016", "Legal-DMS-Restricted", "DEST-VND-005", 19_500_000, "", "Shared M&A dossier with Helios eDiscovery (missing signed DSA!)"),
        ("EMP-021", "share", "ASSET-008", "SharePoint-Vendor-Bridge", "DEST-VND-004", 15_000_000, "", "Transferred blueprint to unapproved Delta Logistics workspace (no DSA, expired)"),
        ("EMP-030", "transfer", "ASSET-013", "HRIS-Vault", "DEST-PER-DROPBOX", 8_300_000, "", "Copied executive compensation bands to personal Dropbox"),
    ]
    for idx, c in enumerate(unauth_cases):
        add_row(*c, 12 + idx, 14 + (idx % 5), 10 + idx * 5)

    # 7 Vendor access after contract end (VND-003 ended 2026-08-31, VND-004 ended 2026-07-15)
    vendor_gap_cases = [
        ("VND-003", "access", "ASSET-012", "SharePoint-Vendor-Bridge", "DEST-VND-003", 6_200_000, "", "Cygnus Payroll accessed benefits schedule after 2026-08-31 contract end"),
        ("VND-003", "download", "ASSET-011", "HRIS-Vault", "DEST-VND-003", 14_000_000, "", "Cygnus Payroll downloaded payroll register without contract extension"),
        ("VND-003", "sync", "ASSET-012", "SharePoint-Vendor-Bridge", "DEST-VND-003", 9_500_000, "", "Automated Cygnus connector synced HR folder post-expiry"),
        ("VND-003", "download", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-VND-003", 11_000_000, "", "Cygnus service account pulled vendor tax pack after expiry"),
        ("VND-004", "access", "ASSET-008", "AWS-S3-Staging", "DEST-VND-004", 7_800_000, "", "Delta Logistics accessed staging workspace after 2026-07-15 contract end"),
        ("VND-004", "download", "ASSET-009", "AWS-S3-Staging", "DEST-VND-004", 5_100_000, "", "Delta Logistics downloaded gateway config with unrevoked grant GRANT-004"),
        ("VND-004", "transfer", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-VND-004", 16_400_000, "", "Delta Logistics transferred tax pack after contract termination"),
    ]
    for idx, c in enumerate(vendor_gap_cases):
        add_row(*c, 15 + idx, 2 + idx, 20 + idx * 4)

    # --- Class C: 15 Suspicious but Authorised ---
    # First 5: Finance Admin bulk access inside approved Q4 audit window (APP-AUDIT-FIN) -> Permitted!
    audit_window_cases = [
        ("EMP-001", "download", "ASSET-001", "SharePoint-Finance", "DEST-INT-ERP", 480_000_000, "APP-AUDIT-FIN", "Bulk statutory ledger export during approved Q4 audit window"),
        ("EMP-002", "download", "ASSET-002", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 390_000_000, "APP-AUDIT-FIN", "Board audit workpapers bulk retrieval in Q4 audit window"),
        ("EMP-001", "access", "ASSET-003", "AWS-S3-Finance-Vault", "DEST-INT-ERP", 520_000_000, "APP-AUDIT-FIN", "Full customer billing audit verification inside Q4 audit window"),
        ("EMP-002", "transfer", "ASSET-005", "SharePoint-Finance", "DEST-INT-ERP", 310_000_000, "APP-AUDIT-FIN", "Off-hours treasury audit archive transfer during approved window"),
        ("EMP-001", "download", "ASSET-004", "SharePoint-Vendor-Bridge", "DEST-INT-SHAREPOINT", 275_000_000, "APP-AUDIT-FIN", "Bulk vendor tax audit compilation in approved Q4 audit window"),
    ]
    for idx, c in enumerate(audit_window_cases):
        add_row(*c, 10 + idx, 22, 10 + idx * 8)

    # Next 10: Unusual (bulk download above baseline / role-classification mismatch / off-hours) with partial context -> needs_review
    review_cases = [
        ("EMP-003", "download", "ASSET-005", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 145_000_000, "", "Bulk forecast download (145 MB vs 60 MB baseline) for quarterly board slides"),
        ("EMP-004", "download", "ASSET-003", "AWS-S3-Finance-Vault", "DEST-INT-ERP", 95_000_000, "", "Financial analyst accessed Restricted billing dataset for variance check"),
        ("EMP-005", "copy", "ASSET-001", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 110_000_000, "", "Analyst copied Restricted ledger during quarter-end close"),
        ("EMP-007", "download", "ASSET-006", "Git-Internal-Sec", "DEST-INT-GIT", 260_000_000, "", "SWE downloaded Restricted runbook bundle during on-call incident"),
        ("EMP-008", "access", "ASSET-011", "HRIS-Vault", "DEST-INT-HRIS", 45_000_000, "", "Platform SWE queried Restricted HRIS schema for data pipeline migration"),
        ("EMP-021", "download", "ASSET-016", "Legal-DMS-Restricted", "DEST-CLD-S3PROD", 420_000_000, "", "IT Ops admin backed up Restricted legal dossier (420 MB vs 300 MB baseline)"),
        ("EMP-026", "access", "ASSET-005", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 18_000_000, "", "Sales AE accessed Confidential cashflow sheet ahead of renewal meeting"),
        ("EMP-029", "download", "ASSET-022", "SharePoint-Sales", "DEST-INT-SHAREPOINT", 88_000_000, "", "Bulk partner checklist download (88 MB vs 40 MB baseline) before partner summit"),
        ("EMP-009", "copy", "ASSET-009", "Git-Internal-Platform", "DEST-CLD-S3PROD", 290_000_000, "", "Frontend engineer copied 290 MB gateway configs to prod staging bucket"),
        ("EMP-013", "download", "ASSET-013", "HRIS-Vault", "DEST-INT-HRIS", 125_000_000, "", "HR BP bulk compensation download (125 MB vs 50 MB baseline) for annual review"),
    ]
    for idx, c in enumerate(review_cases):
        add_row(*c, 6 + idx, 20 + (idx % 3), 5 + idx * 4)

    # --- Class D: 10 Duplicate Data Exposure (ASSET-018, ASSET-019, ASSET-020 in >2 locations) ---
    dup_cases = [
        ("EMP-017", "copy", "ASSET-018", "Legal-DMS-Restricted", "DEST-CLD-BOX", 12_000_000, "", "Copied M&A term sheet across multiple repositories"),
        ("EMP-018", "sync", "ASSET-018", "AWS-S3-Staging", "DEST-CLD-S3PROD", 12_000_000, "", "Synced duplicate M&A term sheet to staging bucket"),
        ("EMP-016", "access", "ASSET-018", "Box-External-Share", "DEST-INT-SHAREPOINT", 12_000_000, "", "Verified replicated M&A term sheet copy"),
        ("EMP-025", "copy", "ASSET-019", "CRM-Vault", "DEST-INT-SHAREPOINT", 8_400_000, "", "Replicated customer contract list to sales SharePoint"),
        ("EMP-020", "sync", "ASSET-019", "SharePoint-Sales", "DEST-CLD-S3PROD", 8_400_000, "", "Synced customer contract list to cloud staging"),
        ("EMP-029", "share", "ASSET-019", "GDrive-Partner-Staging", "DEST-CLD-BOX", 8_400_000, "", "Shared replicated contract list copy for partner ops"),
        ("EMP-010", "copy", "ASSET-020", "SecOps-Vault", "DEST-CLD-S3PROD", 5_600_000, "", "Copied privileged IAM snapshot to S3 backup mirror"),
        ("EMP-021", "sync", "ASSET-020", "AWS-S3-Backup-Mirror", "DEST-INT-GIT", 5_600_000, "", "Synced privileged IAM snapshot across backup nodes"),
        ("EMP-023", "access", "ASSET-020", "Endpoint-Cache-OPS021", "DEST-INT-GIT", 5_600_000, "", "Checked endpoint copy of privileged IAM snapshot"),
        ("EMP-017", "download", "ASSET-018", "Laptop-Sync-EMP017", "DEST-CLD-BOX", 12_000_000, "", "Offline sync of M&A term sheet on endpoint"),
    ]
    for idx, c in enumerate(dup_cases):
        add_row(*c, 8 + idx, 11 + (idx % 6), 12 + idx * 3)

    # --- Class E: 10 Ambiguous / Insufficient Evidence ---
    # Include: 3 activities with missing required telemetry fields (missing destination, missing asset_id, missing actor_id)
    # 4 activities referencing missing-owner (ASSET-023, ASSET-024) or conflicting-owner (ASSET-025)
    # 3 activities with missing/unrecorded destination or pending/unverified approval_ref
    insufficient_cases = [
        # 3 missing required fields
        ("EMP-022", "transfer", "ASSET-007", "Git-Internal-Platform", "", 15_000_000, "", "Telemetry dropped destination endpoint during proxy timeout"),
        ("EMP-004", "download", "", "SharePoint-Finance", "DEST-INT-SHAREPOINT", 24_000_000, "", "Asset identifier missing in legacy gateway log"),
        ("", "upload", "ASSET-009", "Git-Internal-Platform", "DEST-CLD-S3PROD", 9_100_000, "", "Service principal actor_id omitted in API relay event"),
        # 4 missing/conflicting owner (P-008)
        ("EMP-021", "transfer", "ASSET-023", "AWS-S3-Staging", "DEST-CLD-S3PROD", 45_000_000, "", "Migrated legacy DB dump with no recorded data owner"),
        ("EMP-024", "share", "ASSET-023", "AWS-S3-Staging", "DEST-CLD-BOX", 45_000_000, "", "Shared unowned legacy archive with ops review team"),
        ("EMP-020", "access", "ASSET-024", "SharePoint-Temp", "DEST-INT-SHAREPOINT", 18_200_000, "", "Accessed unclassified partner export with missing owner and custodian"),
        ("EMP-005", "share", "ASSET-025", "SharePoint-Finance", "DEST-CLD-BOX", 11_400_000, "", "Shared cross-dept revenue model with conflicting owners EMP-005 vs EMP-026"),
        # 3 ambiguous / unknown destination or unrecorded approval reference
        ("EMP-019", "share", "ASSET-015", "Legal-DMS", "DEST-UNKNOWN-EXT", 7_300_000, "APP-PENDING-99", "Shared DPA template to uncatalogued destination with unverified approval ref"),
        ("EMP-011", "upload", "ASSET-007", "Git-Internal-Platform", "DEST-UNKNOWN-SANDBOX", 13_000_000, "", "Uploaded schema to unregistered sandbox endpoint"),
        ("EMP-030", "transfer", "ASSET-022", "SharePoint-Sales", "", 6_800_000, "APP-UNVERIFIED", "Transfer logged with blank destination and unverified approval token"),
    ]
    for idx, c in enumerate(insufficient_cases):
        add_row(*c, 19 + (idx % 9), 13 + (idx % 6), 3 + idx * 5)

    assert len(rows) == 100, f"Expected 100 activities, got {len(rows)}"
    with (SEED_DIR / "activities.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["activity_id", "timestamp", "actor_id", "action", "asset_id", "source", "destination", "bytes", "approval_ref", "business_purpose", "raw_payload"])
        for r in rows:
            w.writerow(r)

    print(f"Generated seed dataset in {SEED_DIR}:")
    print(f"  departments: {len(departments)}, roles: {len(roles)}, employees: {len(employees_spec)}")
    print(f"  data_assets: {len(assets_spec)}, vendors: {len(vendors)}, destinations: {len(destinations)}")
    print(f"  policies: {len(policies)}, approvals: {len(approvals)}, activities: {len(rows)}")


if __name__ == "__main__":
    generate()
