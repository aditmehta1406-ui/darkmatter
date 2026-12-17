# Entity-Relationship Diagram — Project DARKMATTER

```mermaid
erDiagram
    DEPARTMENTS ||--o{ EMPLOYEES : employs
    ROLES ||--o{ EMPLOYEES : assigns
    EMPLOYEES ||--o{ DATA_ASSETS : owns_or_custodies
    DATA_ASSETS ||--o{ ASSET_LOCATIONS : stored_in
    VENDORS ||--o{ VENDOR_ACCESS : grants
    RAW_ACTIVITY_IMPORTS ||--o{ ACTIVITIES : normalizes_to
    ACTIVITIES ||--|| DECISIONS : evaluated_by
    DECISIONS ||--o{ CASES : escalates_to
    CASES ||--o{ CASE_NOTES : contains
    POLICIES ||--o{ POLICY_VERSIONS : tracks_history

    DEPARTMENTS {
        string id PK
        string name
        string head_employee_id
        string risk_tier
    }
    ROLES {
        string id PK
        string name
        int baseline_download_mb
        text allowed_classifications
    }
    EMPLOYEES {
        string id PK
        string name
        string email
        string department_id FK
        string role_id FK
        string manager_id
        text groups
    }
    DATA_ASSETS {
        string asset_id PK
        string name
        string classification
        string owner_id
        string custodian_id
        text conflicting_owner_ids
        string sha256_hash
        string location
    }
    ASSET_LOCATIONS {
        int id PK
        string asset_id FK
        string location_name
        string location_type
        string recorded_at
        string source_record_id
    }
    VENDORS {
        string vendor_id PK
        string name
        string contract_start
        string contract_end
        bool dsa_flag
        text approved_destinations
        text extension_record
    }
    VENDOR_ACCESS {
        string grant_id PK
        string vendor_id FK
        string asset_workspace
        string granted_on
        string revoked_on
    }
    DESTINATIONS {
        string dest_id PK
        string name
        string type
        string category
        bool approved
    }
    POLICIES {
        string policy_id PK
        string name
        int version
        text condition_json
        string severity
        string outcome
        bool enabled
    }
    APPROVALS {
        string approval_id PK
        text scope
        string valid_from
        string valid_to
        string approver
        text reason
    }
    ACTIVITIES {
        string activity_id PK
        string raw_id FK
        string timestamp_raw
        string timestamp
        string actor_id
        string action
        string asset_id
        string source
        string destination
        int bytes
        string approval_ref
    }
    DECISIONS {
        string decision_id PK
        string activity_id FK
        string state
        string policy_id
        int policy_version
        text evidence_ids
        text uncertainty
        string ownership_status
        text six_questions
    }
    CASES {
        string case_id PK
        string activity_id FK
        string decision_id FK
        string status
        string priority
        string assignee
        text closure_reason
        string reviewer_override_state
    }
    AUDIT_LOGS {
        int id PK
        datetime timestamp
        string who
        string role
        string what
        string object_type
        string object_id
    }
    LINEAGE_EDGES {
        string edge_id PK
        string from_node
        string to_node
        string relation
        string source_record_id
        string source_table
    }
```
