import { useState } from 'react';
import { X, Briefcase, AlertTriangle, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../api';
import { StateBadge } from './StateBadge';

export interface ActivityItem {
  activity_id: string;
  data_source?: string;
  endpoint_id?: string | null;
  device_name?: string | null;
  process_name?: string | null;
  file_path?: string | null;
  file_hash?: string | null;
  collection_source?: string | null;
  event_category?: string | null;
  timestamp: string;
  timestamp_raw: string;
  actor_id: string | null;
  actor_name: string;
  department_name: string;
  role_name: string;
  action: string | null;
  asset_id: string | null;
  asset_name: string;
  classification: string;
  source: string | null;
  destination: string | null;
  destination_name: string;
  destination_type: string;
  destination_approved: boolean;
  bytes: number | null;
  approval_ref: string | null;
  business_purpose: string | null;
  decision_state: string;
  policy_id: string | null;
  policy_version: number | null;
  matched_condition: string | null;
  ownership_status: string;
  ownership_display: string;
  recommended_action: string;
  evidence_ids: string[];
  uncertainty: string[];
  six_questions: {
    what_happened?: string;
    which_policy_applies?: string;
    who_owns_the_data?: string;
    what_evidence_supports_it?: Record<string, unknown>;
    what_remains_uncertain?: string[];
    what_action_is_required?: string;
  };
  case_id: string | null;
  case_status: string | null;
  reviewer_override_state: string | null;
}

interface Props {
  activity: ActivityItem;
  userRole: string;
  onClose: () => void;
  onCaseCreated: (caseId: string) => void;
}

export function InvestigationDrawer({ activity, userRole, onClose, onCaseCreated }: Props) {
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const q = activity.six_questions || {};
  const ev = q.what_evidence_supports_it || {};

  async function handleOpenCase() {
    setCreating(true);
    setError(null);
    try {
      const res = await apiFetch<{ case_id: string }>('/cases', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: activity.activity_id,
          priority: activity.decision_state === 'likely_violation' ? 'high' : 'medium',
        }),
      });
      onCaseCreated(res.case_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <div className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 14 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0, fontSize: 19 }}>{activity.activity_id} — Six-Question Investigation</h2>
              <StateBadge state={activity.decision_state} />
              <span className={`badge ${activity.data_source === 'endpoint_telemetry' ? 'badge-permitted' : 'badge-neutral'}`}>
                {activity.data_source === 'endpoint_telemetry' ? 'LIVE ENDPOINT TELEMETRY' : (activity.data_source || 'seed_demo').toUpperCase()}
              </span>
            </div>
            <p style={{ margin: '4px 0 0', color: '#94a3b8', fontSize: 12 }}>
              Normalized Timestamp: {activity.timestamp} (Raw: {activity.timestamp_raw})
              {activity.endpoint_id ? ` | Endpoint: ${activity.device_name || activity.endpoint_id} (${activity.endpoint_id})` : ''}
              {activity.process_name ? ` | Process: ${activity.process_name}` : ''}
              {activity.collection_source ? ` | Collector: ${activity.collection_source}` : ''}
            </p>
            {activity.file_path && (
              <p style={{ margin: '3px 0 0', color: '#cbd5e1', fontSize: 11.5 }}>
                File Path: <code>{activity.file_path}</code>
              </p>
            )}
          </div>
          <button className="btn btn-secondary btn-sm" onClick={onClose} aria-label="Close investigation panel">
            <X size={16} />
          </button>
        </div>

        {activity.reviewer_override_state && (
          <div className="alert-success" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <ShieldCheck size={16} />
            <span>
              Reviewer Override Active: <strong>{activity.reviewer_override_state}</strong> (Original Engine Decision:{' '}
              <strong>{activity.decision_state}</strong> preserved)
            </span>
          </div>
        )}

        {error && <div className="alert-error">{error}</div>}

        <div className="q-card">
          <h4>1. What happened?</h4>
          <p style={{ margin: 0, fontSize: 13 }}>{q.what_happened || 'Narrative unavailable.'}</p>
        </div>

        <div className="q-card">
          <h4>2. Which policy applies?</h4>
          <p style={{ margin: 0, fontSize: 13 }}>{q.which_policy_applies || 'No policy matched.'}</p>
        </div>

        <div className="q-card">
          <h4>3. Who owns the data?</h4>
          <p style={{ margin: 0, fontSize: 13 }}>
            <strong style={{ color: activity.ownership_status === 'resolved' ? '#34d399' : '#fbbf24' }}>
              {q.who_owns_the_data || activity.ownership_display}
            </strong>
          </p>
        </div>

        <div className="q-card">
          <h4>4. What evidence supports it?</h4>
          <div style={{ fontSize: 12, display: 'grid', gap: 4 }}>
            <div><strong>Event ID:</strong> {String(ev.event_id || activity.activity_id)}</div>
            <div><strong>Actor:</strong> {String(ev.actor || activity.actor_name)}</div>
            <div><strong>Asset:</strong> {String(ev.asset || activity.asset_name)}</div>
            <div><strong>Destination:</strong> {String(ev.destination || activity.destination_name)}</div>
            <div><strong>Policy &amp; Version:</strong> {String(ev.policy_id || 'N/A')} {ev.policy_version ? `v${ev.policy_version}` : ''}</div>
            <div><strong>Approval Record:</strong> {String(ev.approval_record || 'None found')}</div>
            <div><strong>Evidence IDs:</strong> {(activity.evidence_ids || []).join(', ')}</div>
            {Array.isArray(ev.duplicate_locations) && ev.duplicate_locations.length > 0 && (
              <div style={{ color: '#fbbf24' }}>
                <strong>Correlated Duplicate Locations ({ev.duplicate_locations.length}):</strong>{' '}
                {(ev.duplicate_locations as string[]).join(', ')}
              </div>
            )}
          </div>
        </div>

        <div className="q-card">
          <h4>5. What remains uncertain?</h4>
          {activity.uncertainty && activity.uncertainty.length > 0 ? (
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: '#fde68a' }}>
              {activity.uncertainty.map((u, idx) => (
                <li key={idx}>{u}</li>
              ))}
            </ul>
          ) : (
            <p style={{ margin: 0, fontSize: 13, color: '#94a3b8' }}>
              No telemetry gaps, missing fields, or conflicting records detected.
            </p>
          )}
        </div>

        <div className="q-card">
          <h4>6. What action is required?</h4>
          <p style={{ margin: 0, fontSize: 13, display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertTriangle size={15} color="#fbbf24" />
            <span>{q.what_action_is_required || activity.recommended_action}</span>
          </p>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16 }}>
          {activity.case_id ? (
            <span className="badge badge-neutral">
              Linked Case: {activity.case_id} ({activity.case_status})
            </span>
          ) : (
            <span style={{ fontSize: 12, color: '#94a3b8' }}>No case opened yet</span>
          )}

          {userRole !== 'read_only' && (
            <button className="btn btn-primary" disabled={creating} onClick={handleOpenCase}>
              <Briefcase size={15} />
              {activity.case_id ? 'View / Open Linked Case' : creating ? 'Creating...' : 'Open Governance Case'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
