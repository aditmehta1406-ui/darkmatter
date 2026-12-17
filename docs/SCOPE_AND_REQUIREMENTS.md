# Scope & Requirements — Project DARKMATTER

## 1. Purpose
**Project DARKMATTER (Corporate Data Leakage & Governance Intelligence Engine)** is an academic enterprise governance prototype designed to reconstruct how fictional corporate information is accessed, shared, transferred, stored, and potentially exposed across employees, departments, vendors, cloud platforms, and external apps (including AI tools).

> **Data Rule**: LAB / FICTIONAL DATA ONLY. No real corporate, customer, or personal records are used.

## 2. Core Challenge
The engine must **NOT** flag every unusual event as a violation. Instead, it evaluates governance context (approval IDs, role entitlements, data classification, vendor contracts/DSAs, destination allowlists, exceptions, and ownership completeness) to produce four distinct decision states:
- `permitted`
- `likely_violation`
- `needs_review`
- `insufficient_evidence`

## 3. Functional Scope (10 Modules)
1. Executive Governance Dashboard
2. Searchable Activity Explorer + Six-Question Investigation Drawer
3. Employee & Department Access Map
4. Third-Party Vendor Exposure & Lifecycle Tracking
5. Shadow AI Usage Governance
6. Data Ownership & Custodian Identification (`Unresolved` when missing/conflicting)
7. Versioned Policy Rule Library with Live Re-Evaluation
8. Data Movement Graph & Risk Propagation (strictly recorded edges)
9. Governance Case Management (triage, notes, approvals, corrective actions, mandatory closure reason, non-destructive reviewer override)
10. Reports (PDF, DOCX, HTML) + Audit Log + Safe CSV/JSON Ingestion & Retention Controls
