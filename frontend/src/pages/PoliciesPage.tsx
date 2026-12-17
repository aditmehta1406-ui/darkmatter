import { useEffect, useState } from 'react';
import { RefreshCw, History, Plus } from 'lucide-react';
import { apiFetch } from '../api';

interface PolicyItem {
  policy_id: string;
  name: string;
  description: string;
  version: number;
  condition_json: Record<string, unknown>;
  severity: string;
  outcome: string;
  enabled: boolean;
  updated_at: string;
  updated_by: string;
  versions: Array<{
    version: number;
    name: string;
    severity: string;
    outcome: string;
    enabled: boolean;
    changed_by: string;
    changed_at: string;
    change_note: string;
  }>;
}

export function PoliciesPage({ userRole }: { userRole: string }) {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedHistory, setExpandedHistory] = useState<string | null>(null);
  const [editing, setEditing] = useState<PolicyItem | null>(null);
  const [showNew, setShowNew] = useState(false);

  const [formName, setFormName] = useState('');
  const [formDesc, setFormDesc] = useState('');
  const [formSeverity, setFormSeverity] = useState('high');
  const [formOutcome, setFormOutcome] = useState('likely_violation');
  const [formCond, setFormCond] = useState('{}');
  const [formNote, setFormNote] = useState('');

  const canEdit = userRole === 'admin' || userRole === 'reviewer';

  function load() {
    apiFetch<{ policies: PolicyItem[] }>('/policies')
      .then((res) => setPolicies(res.policies))
      .catch((e) => setError(e.message));
  }

  useEffect(() => {
    load();
  }, []);

  async function togglePolicy(pol: PolicyItem) {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ policy: PolicyItem; decision_counts: Record<string, number> }>(
        `/policies/${pol.policy_id}?re_evaluate=true`,
        {
          method: 'PUT',
          body: JSON.stringify({
            name: pol.name,
            description: pol.description,
            condition_json: pol.condition_json,
            severity: pol.severity,
            outcome: pol.outcome,
            enabled: !pol.enabled,
            change_note: `${!pol.enabled ? 'Enabled' : 'Disabled'} via Policy Library`,
          }),
        }
      );
      setStatusMsg(
        `Policy ${pol.policy_id} updated to v${res.policy.version} (${res.policy.enabled ? 'enabled' : 'disabled'}) & re-evaluated: ` +
          JSON.stringify(res.decision_counts)
      );
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function runReEvaluate() {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ decision_counts: Record<string, number> }>('/policies/re-evaluate', {
        method: 'POST',
      });
      setStatusMsg(`Re-evaluation completed: ${JSON.stringify(res.decision_counts)}`);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function startEdit(pol: PolicyItem) {
    setEditing(pol);
    setShowNew(false);
    setFormName(pol.name);
    setFormDesc(pol.description);
    setFormSeverity(pol.severity);
    setFormOutcome(pol.outcome);
    setFormCond(JSON.stringify(pol.condition_json, null, 2));
    setFormNote('');
  }

  async function saveEdit() {
    setError(null);
    try {
      const condParsed = JSON.parse(formCond);
      if (editing) {
        await apiFetch(`/policies/${editing.policy_id}?re_evaluate=true`, {
          method: 'PUT',
          body: JSON.stringify({
            name: formName,
            description: formDesc,
            condition_json: condParsed,
            severity: formSeverity,
            outcome: formOutcome,
            enabled: editing.enabled,
            change_note: formNote || 'Edited policy parameters',
          }),
        });
        setEditing(null);
        setStatusMsg(`Updated ${editing.policy_id} and re-evaluated all activities.`);
      } else if (showNew) {
        await apiFetch('/policies', {
          method: 'POST',
          body: JSON.stringify({
            name: formName,
            description: formDesc,
            condition_json: condParsed,
            severity: formSeverity,
            outcome: formOutcome,
            enabled: true,
            change_note: formNote || 'Created new policy',
          }),
        });
        setShowNew(false);
        setStatusMsg('Created new policy and re-evaluated all activities.');
      }
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Policy Rule Library (Versioned &amp; Live Re-Evaluation)</h2>
          <p>Starter rules P-001 to P-010 stored in DB. Editing or toggling automatically versions and re-evaluates decisions.</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {canEdit && (
            <button
              className="btn btn-secondary"
              onClick={() => {
                setShowNew(true);
                setEditing(null);
                setFormName('');
                setFormDesc('');
                setFormSeverity('high');
                setFormOutcome('likely_violation');
                setFormCond('{"classifications": ["Restricted"], "destination_approved": false}');
                setFormNote('New governance policy');
              }}
            >
              <Plus size={15} /> New Policy
            </button>
          )}
          <button className="btn btn-primary" disabled={userRole === 'read_only'} onClick={runReEvaluate}>
            <RefreshCw size={15} /> Re-evaluate All Activities
          </button>
        </div>
      </div>

      {statusMsg && <div className="alert-success">{statusMsg}</div>}
      {error && <div className="alert-error">{error}</div>}

      {(editing || showNew) && (
        <div className="card" style={{ marginBottom: 16, borderColor: '#3b82f6' }}>
          <h3>{editing ? `Edit Policy ${editing.policy_id}` : 'Create New Policy'}</h3>
          <div style={{ display: 'grid', gap: 10 }}>
            <input className="input" placeholder="Policy Name" value={formName} onChange={(e) => setFormName(e.target.value)} />
            <input className="input" placeholder="Description" value={formDesc} onChange={(e) => setFormDesc(e.target.value)} />
            <div style={{ display: 'flex', gap: 10 }}>
              <select value={formSeverity} onChange={(e) => setFormSeverity(e.target.value)}>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="critical">critical</option>
              </select>
              <select value={formOutcome} onChange={(e) => setFormOutcome(e.target.value)}>
                <option value="likely_violation">likely_violation</option>
                <option value="needs_review">needs_review</option>
                <option value="insufficient_evidence">insufficient_evidence</option>
                <option value="permitted">permitted</option>
              </select>
              <input className="input" style={{ flex: 1 }} placeholder="Change note" value={formNote} onChange={(e) => setFormNote(e.target.value)} />
            </div>
            <textarea rows={4} value={formCond} onChange={(e) => setFormCond(e.target.value)} />
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-primary btn-sm" onClick={saveEdit}>Save &amp; Re-evaluate</button>
              <button className="btn btn-secondary btn-sm" onClick={() => { setEditing(null); setShowNew(false); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div className="card" style={{ overflowX: 'auto' }}>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Version</th>
              <th>Policy Name &amp; Description</th>
              <th>Severity</th>
              <th>Outcome</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {policies.map((p) => (
              <>
                <tr key={p.policy_id}>
                  <td><strong>{p.policy_id}</strong></td>
                  <td><span className="badge badge-neutral">v{p.version}</span></td>
                  <td>
                    <strong>{p.name}</strong>
                    <div style={{ fontSize: 12, color: '#94a3b8' }}>{p.description}</div>
                  </td>
                  <td>{p.severity}</td>
                  <td><code>{p.outcome}</code></td>
                  <td>
                    {p.enabled ? (
                      <span className="badge badge-permitted">Enabled</span>
                    ) : (
                      <span className="badge badge-neutral">Disabled</span>
                    )}
                  </td>
                  <td style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    <button
                      className="btn btn-secondary btn-sm"
                      disabled={!canEdit}
                      onClick={() => togglePolicy(p)}
                    >
                      {p.enabled ? 'Disable' : 'Enable'}
                    </button>
                    <button
                      className="btn btn-secondary btn-sm"
                      disabled={!canEdit}
                      onClick={() => startEdit(p)}
                    >
                      Edit
                    </button>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => setExpandedHistory(expandedHistory === p.policy_id ? null : p.policy_id)}
                    >
                      <History size={13} /> History ({p.versions.length})
                    </button>
                  </td>
                </tr>
                {expandedHistory === p.policy_id && (
                  <tr key={`${p.policy_id}-hist`}>
                    <td colSpan={7} style={{ background: '#0f172a' }}>
                      <strong>Version History for {p.policy_id}</strong>
                      <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 12 }}>
                        {p.versions.map((v) => (
                          <li key={v.version}>
                            <strong>v{v.version}</strong> ({v.enabled ? 'Enabled' : 'Disabled'}, outcome: {v.outcome}) — by {v.changed_by} at {v.changed_at}: <em>{v.change_note}</em>
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
