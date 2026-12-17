# Final Project Report — Project DARKMATTER

## 1. Executive Summary
Project DARKMATTER delivers a full-stack Corporate Data Leakage & Governance Intelligence Engine using FastAPI, SQLAlchemy, React, Recharts, and Cytoscape.js. Evaluated on 100 fictional corporate activities across 6 departments, 8 roles, 30 employees, 25 data assets, 5 vendors, and 10 versioned policies, the engine reduces alert fatigue by distinguishing legitimate approved workflows (45 events, including Finance Admin bulk audit-window exports) from confirmed likely violations (25 events: 10 Shadow AI uploads, 8 unauthorized shares, 7 post-contract vendor accesses), contextual review events (20 events: 10 role/volume anomalies and 10 duplicate-exposure events), and insufficient-evidence cases (10 events).

## 2. Measurable Value
- **False-Positive Reduction**: Instead of flagging all 45+ unusual or high-volume events as violations, context-aware evaluation isolates 25 confirmed likely violations (25% of total telemetry), while preserving 5 bulk audit-window transfers as `permitted` with explicit `APP-AUDIT-FIN` evidence.
- **Auditability & Accountability**: Every decision is accompanied by a Six-Question Investigation explanation, explicit uncertainty list, `Unresolved` ownership labeling (never fabricated), and immutable audit logging.

## 3. Known Limitations & Future Work
- Uses simulated CSV/JSON telemetry rather than live CASB/DLP/IAM API webhooks.
- Rule evaluation is deterministic and threshold-based; future work could layer anomaly scoring as an advisory signal without overriding explicit policy precedence.
- Authentication uses lab-seeded local accounts rather than enterprise SSO/OIDC.
