import { useEffect, useState } from 'react';
import { Download, ShieldAlert, MessageSquarePlus } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { StateBadge } from '../components/StateBadge';

interface CaseItem {
  case_id: string;
  activity_id: string;
  decision_id: string;
  title: string;
  status: string;
  priority: string;
  assignee: string | null;
  evidence_refs: string[];
  approvals: string[];
  corrective_actions: string[];
  closure_reason: string | null;
  decision_state: string;
  policy_id: string | null;
  policy_version: number | null;
  ownership_display: string;
  reviewer_override_state: string | null;
  reviewer_override_reason: string | null;
  reviewer_override_by: string | null;
  notes: Array<{ id: number; author: string; note_text: string; created_at: string }>;
}

export function CasesPage({ userRole }: { userRole: string }) {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [selected, setSelected] = useState<CaseItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  // Create quick case
  const [newActivityId, setNewActivityId] = useState('ACT-041');

  // Edit fields
  const [assignee, setAssignee] = useState('');
  const [status, setStatus] = useState('open');
  const [priority, setPriority] = useState('high');
  const [approvalInput, setApprovalInput] = useState('');
  const [actionInput, setActionInput] = useState('');
  const [closureReason, setClosureReason] = useState('');
  const [noteText, setNoteText] = useState('');

  // Reviewer override
  const [overrideState, setOverrideState] = useState('permitted');
  const [overrideReason, setOverrideReason] = useState('');

  const isReadOnly = userRole === 'read_only';
  const canOverride = userRole === 'reviewer' || userRole === 'admin';

  function load(selectId?: string) {
    apiFetch<{ cases: CaseItem[] }>('/cases')
      .then((res) => {
        setCases(res.cases);
        const target = selectId ? res.cases.find((c) => c.case_id === selectId) : (selected ? res.cases.find((c) => c.case_id === selected.case_id) : res.cases[0]);
        if (target) syncSelected(target);
      })
      .catch((e) => setError(e.message));
  }

  function syncSelected(c: CaseItem) {
    setSelected(c);
    setAssignee(c.assignee || '');
    setStatus(c.status);
    setPriority(c.priority);
    setClosureReason(c.closure_reason || '');
  }

  useEffect(() => {
    load();
  }, []);

  async function handleCreateCase() {
    setError(null);
    setMsg(null);
    try {
      const c = await apiFetch<CaseItem>('/cases', {
        method: 'POST',
        body: JSON.stringify({ activity_id: newActivityId.trim(), priority: 'high' }),
      });
      setMsg(`Opened case ${c.case_id} for ${c.activity_id}`);
      load(c.case_id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleUpdateCase() {
    if (!selected) return;
    setError(null);
    setMsg(null);
    try {
      const updatedApprovals = approvalInput.trim()
        ? [...selected.approvals, approvalInput.trim()]
        : selected.approvals;
      const updatedActions = actionInput.trim()
        ? [...selected.corrective_actions, actionInput.trim()]
        : selected.corrective_actions;

      const c = await apiFetch<CaseItem>(`/cases/${selected.case_id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          priority,
          assignee: assignee || null,
          approvals: updatedApprovals,
          corrective_actions: updatedActions,
          closure_reason: closureReason || null,
        }),
      });
      setApprovalInput('');
      setActionInput('');
      setMsg(`Updated case ${c.case_id} (status: ${c.status})`);
      load(c.case_id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleAddNote() {
    if (!selected || !noteText.trim()) return;
    setError(null);
    try {
      await apiFetch(`/cases/${selected.case_id}/notes`, {
        method: 'POST',
        body: JSON.stringify({ note_text: noteText }),
      });
      setNoteText('');
      load(selected.case_id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleOverride() {
    if (!selected) return;
    setError(null);
    setMsg(null);
    try {
      const c = await apiFetch<CaseItem>(`/cases/${selected.case_id}/override`, {
        method: 'POST',
        body: JSON.stringify({ override_state: overrideState, reason: overrideReason }),
      });
      setOverrideReason('');
      setMsg(`Reviewer override stored (${c.reviewer_override_state}); original engine decision (${c.decision_state}) preserved.`);
      load(c.case_id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Governance Case Management</h2>
          <p>Triage incidents, track evidence &amp; corrective actions, require closure reasons, and record non-destructive reviewer overrides</p>
        </div>
        {!isReadOnly && (
          <div style={{ display: 'flex', gap: 8 }}>
            <input className="input" style={{ width: 120 }} value={newActivityId} onChange={(e) => setNewActivityId(e.target.value)} placeholder="ACT-041" />
            <button className="btn btn-primary btn-sm" onClick={handleCreateCase}>+ Create Case from Activity</button>
          </div>
        )}
      </div>

      {msg && <div className="alert-success">{msg}</div>}
      {error && <div className="alert-error">{error}</div>}

      <div className="grid-2" style={{ gridTemplateColumns: '1fr 1.5fr' }}>
        <div className="card">
          <h3>Active &amp; Closed Cases ({cases.length})</h3>
          {cases.length === 0 ? (
            <p style={{ fontSize: 13, color: '#94a3b8' }}>No cases opened yet. Create one above or from the Activity Explorer drawer.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Activity</th>
                  <th>Status</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c) => (
                  <tr
                    key={c.case_id}
                    className="clickable"
                    style={{ background: selected?.case_id === c.case_id ? 'rgba(59,130,246,0.14)' : undefined }}
                    onClick={() => syncSelected(c)}
                  >
                    <td>
                      <strong>{c.case_id}</strong>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{c.assignee || 'Unassigned'}</div>
                    </td>
                    <td>{c.activity_id}</td>
                    <td><span className="badge badge-neutral">{c.status}</span></td>
                    <td><StateBadge state={c.decision_state} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          {selected ? (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
                <div>
                  <h3 style={{ margin: 0 }}>{selected.case_id}: {selected.title}</h3>
                  <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 4 }}>
                    Original Engine Decision: <StateBadge state={selected.decision_state} />{' '}
                    {selected.reviewer_override_state && (
                      <span className="badge badge-permitted" style={{ marginLeft: 6 }}>
                        Override: {selected.reviewer_override_state} (by {selected.reviewer_override_by})
                      </span>
                    )}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button className="btn btn-secondary btn-sm" onClick={() => apiDownload(`/reports/case/${selected.case_id}?format=pdf`, `${selected.case_id}.pdf`)}>
                    <Download size={13} /> PDF
                  </button>
                  <button className="btn btn-secondary btn-sm" onClick={() => apiDownload(`/reports/case/${selected.case_id}?format=docx`, `${selected.case_id}.docx`)}>
                    <Download size={13} /> DOCX
                  </button>
                  <button className="btn btn-secondary btn-sm" onClick={() => apiDownload(`/reports/case/${selected.case_id}?format=html`, `${selected.case_id}.html`)}>
                    <Download size={13} /> HTML
                  </button>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10, marginBottom: 12 }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Status</label>
                  <select style={{ width: '100%' }} value={status} disabled={isReadOnly} onChange={(e) => setStatus(e.target.value)}>
                    <option value="open">open</option>
                    <option value="in_triage">in_triage</option>
                    <option value="pending_approval">pending_approval</option>
                    <option value="closed">closed</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Priority</label>
                  <select style={{ width: '100%' }} value={priority} disabled={isReadOnly} onChange={(e) => setPriority(e.target.value)}>
                    <option value="low">low</option>
                    <option value="medium">medium</option>
                    <option value="high">high</option>
                    <option value="critical">critical</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Assignee</label>
                  <input className="input" style={{ width: '100%' }} disabled={isReadOnly} value={assignee} onChange={(e) => setAssignee(e.target.value)} />
                </div>
              </div>

              <div style={{ fontSize: 12, marginBottom: 10 }}>
                <div><strong>Evidence Refs:</strong> {selected.evidence_refs.join(', ') || 'None'}</div>
                <div><strong>Approvals Attached:</strong> {selected.approvals.join(', ') || 'None'}</div>
                <div><strong>Corrective Actions:</strong> {selected.corrective_actions.join(' | ') || 'None'}</div>
                <div><strong>Ownership:</strong> {selected.ownership_display}</div>
              </div>

              {!isReadOnly && (
                <div style={{ display: 'grid', gap: 8, marginBottom: 14 }}>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input className="input" style={{ flex: 1 }} placeholder="Add approval ref (e.g. APP-RETRO-01)" value={approvalInput} onChange={(e) => setApprovalInput(e.target.value)} />
                    <input className="input" style={{ flex: 1 }} placeholder="Add corrective action" value={actionInput} onChange={(e) => setActionInput(e.target.value)} />
                  </div>
                  <input
                    className="input"
                    placeholder="Closure reason (MANDATORY when closing case)"
                    value={closureReason}
                    onChange={(e) => setClosureReason(e.target.value)}
                  />
                  <button className="btn btn-primary btn-sm" onClick={handleUpdateCase}>Save Case Updates</button>
                </div>
              )}

              <div style={{ borderTop: '1px solid #334155', paddingTop: 12, marginBottom: 14 }}>
                <h4 style={{ margin: '0 0 8px', fontSize: 13 }}>Investigation Notes ({selected.notes.length})</h4>
                <ul style={{ margin: '0 0 8px', paddingLeft: 18, fontSize: 12 }}>
                  {selected.notes.map((n) => (
                    <li key={n.id}><strong>{n.author}</strong>: {n.note_text}</li>
                  ))}
                </ul>
                {!isReadOnly && (
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input className="input" style={{ flex: 1 }} placeholder="Add investigation note..." value={noteText} onChange={(e) => setNoteText(e.target.value)} />
                    <button className="btn btn-secondary btn-sm" onClick={handleAddNote}><MessageSquarePlus size={14} /> Add Note</button>
                  </div>
                )}
              </div>

              {canOverride && (
                <div style={{ borderTop: '1px solid #334155', paddingTop: 12 }}>
                  <h4 style={{ margin: '0 0 6px', fontSize: 13, display: 'flex', alignItems: 'center', gap: 6, color: '#fbbf24' }}>
                    <ShieldAlert size={14} /> Reviewer Override (Preserves Original Engine Decision)
                  </h4>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <select value={overrideState} onChange={(e) => setOverrideState(e.target.value)}>
                      <option value="permitted">permitted</option>
                      <option value="needs_review">needs_review</option>
                      <option value="likely_violation">likely_violation</option>
                      <option value="insufficient_evidence">insufficient_evidence</option>
                    </select>
                    <input className="input" style={{ flex: 1 }} placeholder="Justification for override (mandatory)" value={overrideReason} onChange={(e) => setOverrideReason(e.target.value)} />
                    <button className="btn btn-danger btn-sm" onClick={handleOverride}>Record Override</button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div style={{ color: '#94a3b8', fontSize: 13 }}>Select a case from the left list to inspect or update.</div>
          )}
        </div>
      </div>
    </div>
  );
}
