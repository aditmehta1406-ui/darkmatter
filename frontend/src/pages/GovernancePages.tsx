import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { apiFetch } from '../api';
import { StateBadge } from '../components/StateBadge';

const ALL_CLASSIFICATIONS = ['Public', 'Internal', 'Confidential', 'Restricted'];

interface RoleConfig {
  id: string;
  name: string;
  description: string;
  baseline_download_mb: number;
  allowed_classifications: string[];
  employee_count?: number;
}

export function AccessMapPage({ userRole }: { userRole: string }) {
  const [data, setData] = useState<{ employees: Array<Record<string, unknown>> } | null>(null);
  const [roles, setRoles] = useState<RoleConfig[]>([]);
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [editingRole, setEditingRole] = useState<RoleConfig | null>(null);
  const [creatingRole, setCreatingRole] = useState(false);
  const [roleName, setRoleName] = useState('');
  const [roleDesc, setRoleDesc] = useState('');
  const [roleBaseline, setRoleBaseline] = useState('50');
  const [roleClasses, setRoleClasses] = useState<string[]>(['Public', 'Internal']);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const isAdmin = userRole === 'admin';

  function loadAll() {
    apiFetch<{ employees: Array<Record<string, unknown>> }>('/access-map').then(setData).catch((e) => setErr(e.message));
    apiFetch<{ roles: RoleConfig[] }>('/roles').then((r) => setRoles(r.roles)).catch((e) => setErr(e.message));
  }

  useEffect(() => {
    loadAll();
  }, []);

  function openEditRole(r: RoleConfig) {
    setCreatingRole(false);
    setEditingRole(r);
    setRoleName(r.name);
    setRoleDesc(r.description);
    setRoleBaseline(String(r.baseline_download_mb));
    setRoleClasses(r.allowed_classifications || []);
    setErr(null);
    setMsg(null);
  }

  function openNewRole() {
    setEditingRole(null);
    setCreatingRole(true);
    setRoleName('');
    setRoleDesc('');
    setRoleBaseline('50');
    setRoleClasses(['Public', 'Internal']);
    setErr(null);
    setMsg(null);
  }

  function toggleRoleClass(cls: string) {
    setRoleClasses((prev) => (prev.includes(cls) ? prev.filter((c) => c !== cls) : [...prev, cls]));
  }

  async function saveRole() {
    setErr(null);
    setMsg(null);
    const baselineNum = Number(roleBaseline);
    if (!Number.isFinite(baselineNum) || baselineNum < 0) {
      setErr('Baseline download threshold must be a non-negative number.');
      return;
    }
    if (roleClasses.length === 0) {
      setErr('Select at least one allowed data classification.');
      return;
    }
    try {
      if (editingRole) {
        await apiFetch(`/roles/${editingRole.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            name: roleName,
            description: roleDesc,
            baseline_download_mb: Math.floor(baselineNum),
            allowed_classifications: roleClasses,
          }),
        });
        setMsg(`Updated role ${editingRole.id} and re-evaluated activity decisions.`);
        setEditingRole(null);
      } else if (creatingRole) {
        await apiFetch('/roles', {
          method: 'POST',
          body: JSON.stringify({
            name: roleName,
            description: roleDesc,
            baseline_download_mb: Math.floor(baselineNum),
            allowed_classifications: roleClasses,
          }),
        });
        setMsg('Created new role definition.');
        setCreatingRole(false);
      }
      loadAll();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  if (!data) return <div className="card">Loading Employee &amp; Department Access Map...</div>;

  const rows = onlyFlagged
    ? data.employees.filter((e) => Boolean(e.excessive_access) || Boolean(e.role_inconsistent) || Number(e.violations) > 0)
    : data.employees;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Employee &amp; Department Access Map</h2>
          <p>{data.employees.length} employees mapped across departments and {roles.length} configurable roles with excessive access &amp; entitlement checks</p>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          {isAdmin && (
            <button className="btn btn-secondary btn-sm" onClick={openNewRole}>
              + New Role Rule
            </button>
          )}
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
            <input type="checkbox" checked={onlyFlagged} onChange={(e) => setOnlyFlagged(e.target.checked)} />
            Show flagged / excessive access only
          </label>
        </div>
      </div>

      {msg && <div className="alert-success">{msg}</div>}
      {err && <div className="alert-error">{err}</div>}

      {(editingRole || creatingRole) && (
        <div className="card" style={{ marginBottom: 16, borderColor: '#3b82f6' }}>
          <h3>{editingRole ? `Edit Role Rule: ${editingRole.id}` : 'Create Role & Access Rule'}</h3>
          <div style={{ display: 'grid', gap: 10 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 180px', gap: 10 }}>
              <input className="input" placeholder="Role Name" value={roleName} onChange={(e) => setRoleName(e.target.value)} />
              <input
                className="input"
                type="number"
                min={0}
                placeholder="Baseline MB"
                value={roleBaseline}
                onChange={(e) => setRoleBaseline(e.target.value)}
              />
            </div>
            <input className="input" placeholder="Role description" value={roleDesc} onChange={(e) => setRoleDesc(e.target.value)} />
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', fontSize: 13 }}>
              <strong>Allowed Classifications:</strong>
              {ALL_CLASSIFICATIONS.map((cls) => (
                <label key={cls} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <input type="checkbox" checked={roleClasses.includes(cls)} onChange={() => toggleRoleClass(cls)} />
                  {cls}
                </label>
              ))}
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-primary btn-sm" onClick={saveRole}>Save Role &amp; Re-evaluate</button>
              <button className="btn btn-secondary btn-sm" onClick={() => { setEditingRole(null); setCreatingRole(false); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div className="card" style={{ marginBottom: 18, overflowX: 'auto' }}>
        <h3>Role Entitlement &amp; Download Baseline Rules ({roles.length})</h3>
        <table>
          <thead>
            <tr>
              <th>Role ID</th>
              <th>Role Name</th>
              <th>Allowed Classifications</th>
              <th>Baseline Threshold</th>
              <th>Employees</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {roles.map((r) => (
              <tr key={r.id}>
                <td><strong>{r.id}</strong></td>
                <td>
                  <div><strong>{r.name}</strong></div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>{r.description}</div>
                </td>
                <td>{r.allowed_classifications.join(', ')}</td>
                <td>{r.baseline_download_mb} MB</td>
                <td>{r.employee_count ?? 0}</td>
                <td>
                  <button className="btn btn-secondary btn-sm" disabled={!isAdmin} onClick={() => openEditRole(r)}>
                    {isAdmin ? 'Configure' : 'Admin Only'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card" style={{ overflowX: 'auto' }}>
        <table>
          <thead>
            <tr>
              <th>Employee</th>
              <th>Department</th>
              <th>Role</th>
              <th>Groups</th>
              <th>Allowed Classes</th>
              <th>Baseline / Max (MB)</th>
              <th>Events</th>
              <th>Governance Flags</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={String(e.employee_id)}>
                <td>
                  <strong>{String(e.name)}</strong>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>{String(e.employee_id)}</div>
                </td>
                <td>{String(e.department)}</td>
                <td>{String(e.role)}</td>
                <td style={{ fontSize: 11 }}>{(e.groups as string[]).join(', ')}</td>
                <td style={{ fontSize: 11 }}>{(e.allowed_classifications as string[]).join(', ')}</td>
                <td>{String(e.baseline_download_mb)} MB / <strong>{String(e.max_observed_mb)} MB</strong></td>
                <td>{String(e.activity_count)}</td>
                <td style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                  {Boolean(e.excessive_access) && <span className="badge badge-needs_review">Excessive Volume</span>}
                  {Boolean(e.role_inconsistent) && <span className="badge badge-needs_review">Role Mismatch</span>}
                  {Number(e.violations) > 0 && <span className="badge badge-likely_violation">{String(e.violations)} Violation(s)</span>}
                  {!e.excessive_access && !e.role_inconsistent && Number(e.violations) === 0 && (
                    <span className="badge badge-permitted">Normal</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

interface ApprovalItem {
  approval_id: string;
  scope: Record<string, unknown>;
  valid_from: string;
  valid_to: string;
  approver: string;
  reason: string;
  status: string;
  evidence_refs: string[];
}

export function ThirdPartyPage({ userRole }: { userRole: string }) {
  const [data, setData] = useState<{
    vendors: Array<Record<string, unknown>>;
    available_destinations?: Array<{ dest_id: string; name: string; type: string; approved: boolean }>;
  } | null>(null);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [editingVendorId, setEditingVendorId] = useState<string | null>(null);
  const [creatingVendor, setCreatingVendor] = useState(false);
  const [vName, setVName] = useState('');
  const [vDesc, setVDesc] = useState('');
  const [vStart, setVStart] = useState('2026-01-01');
  const [vEnd, setVEnd] = useState('2026-12-31');
  const [vDsa, setVDsa] = useState(true);
  const [vDests, setVDests] = useState<string[]>([]);
  const [vExtUntil, setVExtUntil] = useState('');
  const [vExtApproval, setVExtApproval] = useState('');
  const [vExtReason, setVExtReason] = useState('');

  const [editingApprId, setEditingApprId] = useState<string | null>(null);
  const [creatingAppr, setCreatingAppr] = useState(false);
  const [aValidFrom, setAValidFrom] = useState('2026-01-01T00:00:00Z');
  const [aValidTo, setAValidTo] = useState('2027-06-30T23:59:59Z');
  const [aApprover, setAApprover] = useState('EMP-016');
  const [aReason, setAReason] = useState('');
  const [aStatus, setAStatus] = useState('active');
  const [aScopeJson, setAScopeJson] = useState('{"vendor_id": "VND-001", "destination": "DEST-VND-001", "classifications": ["Confidential"]}');
  const [aEvidence, setAEvidence] = useState('');

  const canEdit = userRole === 'admin' || userRole === 'reviewer';

  function loadAll() {
    apiFetch<typeof data>('/vendors').then(setData).catch((e) => setErr(e.message));
    apiFetch<{ approvals: ApprovalItem[] }>('/approvals').then((r) => setApprovals(r.approvals)).catch((e) => setErr(e.message));
  }

  useEffect(() => {
    loadAll();
  }, []);

  function startEditVendor(v: Record<string, unknown>) {
    const ext = v.extension_record as { extended_until?: string; approval_id?: string; reason?: string } | null;
    setCreatingVendor(false);
    setEditingVendorId(String(v.vendor_id));
    setVName(String(v.name));
    setVDesc(String(v.description || ''));
    setVStart(String(v.contract_start));
    setVEnd(String(v.contract_end));
    setVDsa(Boolean(v.dsa_flag));
    setVDests((v.approved_destinations as string[]) || []);
    setVExtUntil(ext?.extended_until || '');
    setVExtApproval(ext?.approval_id || '');
    setVExtReason(ext?.reason || '');
    setErr(null);
    setMsg(null);
  }

  function startNewVendor() {
    setEditingVendorId(null);
    setCreatingVendor(true);
    setVName('');
    setVDesc('');
    setVStart('2026-01-01');
    setVEnd('2027-01-01');
    setVDsa(true);
    setVDests([]);
    setVExtUntil('');
    setVExtApproval('');
    setVExtReason('');
    setErr(null);
    setMsg(null);
  }

  async function saveVendor() {
    setErr(null);
    setMsg(null);
    const payload = {
      name: vName,
      description: vDesc,
      contract_start: vStart,
      contract_end: vEnd,
      dsa_flag: vDsa,
      approved_destinations: vDests,
      extension_record: vExtUntil.trim()
        ? { extended_until: vExtUntil.trim(), approval_id: vExtApproval.trim() || null, reason: vExtReason.trim() }
        : null,
    };
    try {
      if (editingVendorId) {
        await apiFetch(`/vendors/${editingVendorId}`, { method: 'PUT', body: JSON.stringify(payload) });
        setMsg(`Updated vendor ${editingVendorId} and re-evaluated decisions.`);
        setEditingVendorId(null);
      } else {
        await apiFetch('/vendors', { method: 'POST', body: JSON.stringify(payload) });
        setMsg('Created new vendor record and re-evaluated decisions.');
        setCreatingVendor(false);
      }
      loadAll();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  async function revokeGrant(grantId: string) {
    setErr(null);
    setMsg(null);
    const today = new Date().toISOString().slice(0, 10);
    try {
      await apiFetch(`/vendors/grants/${grantId}/revoke`, {
        method: 'PATCH',
        body: JSON.stringify({ revoked_on: today }),
      });
      setMsg(`Revoked grant ${grantId} on ${today} and re-evaluated vendor decisions.`);
      loadAll();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  async function addGrant(vendorId: string) {
    const ws = window.prompt(`Workspace name for ${vendorId} access grant:`, 'SharePoint-Vendor-Bridge');
    if (!ws) return;
    setErr(null);
    try {
      await apiFetch(`/vendors/${vendorId}/grants`, {
        method: 'POST',
        body: JSON.stringify({ asset_workspace: ws, granted_on: new Date().toISOString().slice(0, 10) }),
      });
      setMsg(`Added access grant on ${ws} for ${vendorId}.`);
      loadAll();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  function startEditApproval(a: ApprovalItem) {
    setCreatingAppr(false);
    setEditingApprId(a.approval_id);
    setAValidFrom(a.valid_from);
    setAValidTo(a.valid_to);
    setAApprover(a.approver);
    setAReason(a.reason);
    setAStatus(a.status || 'active');
    setAScopeJson(JSON.stringify(a.scope, null, 2));
    setAEvidence((a.evidence_refs || []).join(', '));
    setErr(null);
    setMsg(null);
  }

  function startNewApproval() {
    setEditingApprId(null);
    setCreatingAppr(true);
    setAValidFrom('2026-01-01T00:00:00Z');
    setAValidTo('2027-06-30T23:59:59Z');
    setAApprover('EMP-016');
    setAReason('');
    setAStatus('active');
    setAScopeJson('{"department_id": "DEPT-FIN", "destination": "DEST-VND-001", "classifications": ["Confidential"]}');
    setAEvidence('');
    setErr(null);
    setMsg(null);
  }

  async function saveApproval() {
    setErr(null);
    setMsg(null);
    try {
      const scopeObj = JSON.parse(aScopeJson);
      const evList = aEvidence
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean);
      const payload = {
        scope: scopeObj,
        valid_from: aValidFrom,
        valid_to: aValidTo,
        approver: aApprover,
        reason: aReason,
        status: aStatus,
        evidence_refs: evList,
      };
      if (editingApprId) {
        await apiFetch(`/approvals/${editingApprId}`, { method: 'PUT', body: JSON.stringify(payload) });
        setMsg(`Updated approval ${editingApprId} and re-evaluated decisions.`);
        setEditingApprId(null);
      } else {
        await apiFetch('/approvals', { method: 'POST', body: JSON.stringify(payload) });
        setMsg('Created approval record and re-evaluated decisions.');
        setCreatingAppr(false);
      }
      loadAll();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  if (!data) return <div className="card">Loading Third-Party Exposure...</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Third-Party Vendor Exposure &amp; Approval Lifecycle</h2>
          <p>Configurable vendors, contract windows, Data-Sharing Agreements (DSA), grants, extensions, and approval exceptions</p>
        </div>
        {canEdit && (
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-secondary btn-sm" onClick={startNewVendor}>+ New Vendor</button>
            <button className="btn btn-primary btn-sm" onClick={startNewApproval}>+ New Approval</button>
          </div>
        )}
      </div>

      {msg && <div className="alert-success">{msg}</div>}
      {err && <div className="alert-error">{err}</div>}

      {(editingVendorId || creatingVendor) && (
        <div className="card" style={{ marginBottom: 16, borderColor: '#3b82f6' }}>
          <h3>{editingVendorId ? `Edit Vendor ${editingVendorId}` : 'Register New Vendor'}</h3>
          <div style={{ display: 'grid', gap: 10 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 160px 160px', gap: 10 }}>
              <input className="input" placeholder="Vendor Name" value={vName} onChange={(e) => setVName(e.target.value)} />
              <input className="input" type="date" value={vStart} onChange={(e) => setVStart(e.target.value)} title="Contract Start" />
              <input className="input" type="date" value={vEnd} onChange={(e) => setVEnd(e.target.value)} title="Contract End" />
            </div>
            <input className="input" placeholder="Vendor description / engagement purpose" value={vDesc} onChange={(e) => setVDesc(e.target.value)} />
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
              <input type="checkbox" checked={vDsa} onChange={(e) => setVDsa(e.target.checked)} />
              Signed Data-Sharing Agreement (DSA) Active
            </label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, fontSize: 12 }}>
              <strong>Approved Destinations:</strong>
              {(data.available_destinations || []).map((d) => (
                <label key={d.dest_id} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <input
                    type="checkbox"
                    checked={vDests.includes(d.dest_id)}
                    onChange={() =>
                      setVDests((prev) => (prev.includes(d.dest_id) ? prev.filter((x) => x !== d.dest_id) : [...prev, d.dest_id]))
                    }
                  />
                  {d.dest_id} ({d.name})
                </label>
              ))}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '160px 180px 1fr', gap: 10 }}>
              <input className="input" placeholder="Ext. Until (YYYY-MM-DD)" value={vExtUntil} onChange={(e) => setVExtUntil(e.target.value)} />
              <input className="input" placeholder="Ext. Approval ID" value={vExtApproval} onChange={(e) => setVExtApproval(e.target.value)} />
              <input className="input" placeholder="Extension Reason" value={vExtReason} onChange={(e) => setVExtReason(e.target.value)} />
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-primary btn-sm" onClick={saveVendor}>Save Vendor &amp; Re-evaluate</button>
              <button className="btn btn-secondary btn-sm" onClick={() => { setEditingVendorId(null); setCreatingVendor(false); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {(editingApprId || creatingAppr) && (
        <div className="card" style={{ marginBottom: 16, borderColor: '#10b981' }}>
          <h3>{editingApprId ? `Edit Approval ${editingApprId}` : 'Create Approval / Exception Record'}</h3>
          <div style={{ display: 'grid', gap: 10 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 160px 140px', gap: 10 }}>
              <input className="input" placeholder="Valid From (ISO)" value={aValidFrom} onChange={(e) => setAValidFrom(e.target.value)} />
              <input className="input" placeholder="Valid To (ISO)" value={aValidTo} onChange={(e) => setAValidTo(e.target.value)} />
              <input className="input" placeholder="Approver ID" value={aApprover} onChange={(e) => setAApprover(e.target.value)} />
              <select value={aStatus} onChange={(e) => setAStatus(e.target.value)}>
                <option value="active">active</option>
                <option value="revoked">revoked</option>
                <option value="expired">expired</option>
              </select>
            </div>
            <input className="input" placeholder="Approval business reason" value={aReason} onChange={(e) => setAReason(e.target.value)} />
            <input className="input" placeholder="Evidence references (comma-separated, e.g. TICKET-101, DOC-9)" value={aEvidence} onChange={(e) => setAEvidence(e.target.value)} />
            <textarea rows={3} value={aScopeJson} onChange={(e) => setAScopeJson(e.target.value)} />
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-primary btn-sm" onClick={saveApproval}>Save Approval &amp; Re-evaluate</button>
              <button className="btn btn-secondary btn-sm" onClick={() => { setEditingApprId(null); setCreatingAppr(false); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gap: 16 }}>
        {data.vendors.map((v) => {
          const ext = v.extension_record as { extended_until?: string; approval_id?: string; reason?: string } | null;
          const acts = v.activities as Array<Record<string, unknown>>;
          const grants = v.grants as Array<Record<string, unknown>>;
          return (
            <div key={String(v.vendor_id)} className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
                <div>
                  <h3 style={{ margin: 0 }}>{String(v.name)} ({String(v.vendor_id)})</h3>
                  {Boolean(v.description) && <div style={{ fontSize: 12, color: '#cbd5e1', marginTop: 2 }}>{String(v.description)}</div>}
                  <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 3 }}>
                    Contract: {String(v.contract_start)} → {String(v.contract_end)} | Effective End: <strong>{String(v.effective_end)}</strong>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                  {v.dsa_flag ? (
                    <span className="badge badge-permitted">DSA Signed</span>
                  ) : (
                    <span className="badge badge-likely_violation">DSA Missing</span>
                  )}
                  {ext && (
                    <span className="badge badge-permitted">
                      Valid Extension ({ext.approval_id} → {ext.extended_until})
                    </span>
                  )}
                  {Number(v.post_end_access_count) > 0 && (
                    <span className="badge badge-likely_violation">
                      {String(v.post_end_access_count)} Post-Expiry Access Flagged
                    </span>
                  )}
                  {canEdit && (
                    <>
                      <button className="btn btn-secondary btn-sm" onClick={() => startEditVendor(v)}>Edit Vendor</button>
                      <button className="btn btn-secondary btn-sm" onClick={() => addGrant(String(v.vendor_id))}>+ Grant</button>
                    </>
                  )}
                </div>
              </div>

              <div style={{ fontSize: 12, marginBottom: 10, color: '#cbd5e1', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                <strong>Grants:</strong>
                {grants.length === 0 ? (
                  <span>None recorded</span>
                ) : (
                  grants.map((g) => (
                    <span key={String(g.grant_id)} style={{ background: '#0f172a', padding: '3px 8px', borderRadius: 6, border: '1px solid #334155' }}>
                      {String(g.grant_id)} ({String(g.asset_workspace)}, {g.revoked_on ? `revoked ${g.revoked_on}` : 'ACTIVE'})
                      {canEdit && !g.revoked_on && (
                        <button
                          className="btn btn-secondary btn-sm"
                          style={{ marginLeft: 6, padding: '1px 6px', fontSize: 10 }}
                          onClick={() => revokeGrant(String(g.grant_id))}
                        >
                          Revoke
                        </button>
                      )}
                    </span>
                  ))
                )}
              </div>

              {acts.length > 0 ? (
                <table>
                  <thead>
                    <tr>
                      <th>Activity</th>
                      <th>Timestamp</th>
                      <th>Actor</th>
                      <th>Action</th>
                      <th>Asset</th>
                      <th>Lifecycle Status</th>
                      <th>Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {acts.map((a) => (
                      <tr key={String(a.activity_id)}>
                        <td><strong>{String(a.activity_id)}</strong></td>
                        <td>{String(a.timestamp)}</td>
                        <td>{String(a.actor_id)}</td>
                        <td>{String(a.action)}</td>
                        <td>{String(a.asset_id)}</td>
                        <td>
                          {a.after_effective_end ? (
                            <span className="badge badge-likely_violation">After Contract End</span>
                          ) : a.after_original_contract_end ? (
                            <span className="badge badge-permitted">Covered by Valid Extension</span>
                          ) : (
                            <span className="badge badge-neutral">Within Contract</span>
                          )}
                        </td>
                        <td><StateBadge state={String(a.decision_state)} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <div style={{ fontSize: 12, color: '#94a3b8' }}>No recorded activities for this vendor.</div>
              )}
            </div>
          );
        })}
      </div>
      <div className="card" style={{ marginTop: 18, overflowX: 'auto' }}>
        <h3>Approval &amp; Exception Register ({approvals.length})</h3>
        <table>
          <thead>
            <tr>
              <th>Approval ID</th>
              <th>Status</th>
              <th>Window (UTC)</th>
              <th>Approver</th>
              <th>Scope</th>
              <th>Reason &amp; Evidence</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {approvals.map((a) => (
              <tr key={a.approval_id}>
                <td><strong>{a.approval_id}</strong></td>
                <td>
                  <span className={`badge ${a.status === 'active' ? 'badge-permitted' : 'badge-likely_violation'}`}>
                    {a.status}
                  </span>
                </td>
                <td style={{ fontSize: 11 }}>{a.valid_from} → {a.valid_to}</td>
                <td>{a.approver}</td>
                <td style={{ fontSize: 11 }}><code>{JSON.stringify(a.scope)}</code></td>
                <td style={{ fontSize: 12 }}>
                  <div>{a.reason}</div>
                  {a.evidence_refs && a.evidence_refs.length > 0 && (
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>Evidence: {a.evidence_refs.join(', ')}</div>
                  )}
                </td>
                <td>
                  <button className="btn btn-secondary btn-sm" disabled={!canEdit} onClick={() => startEditApproval(a)}>
                    {canEdit ? 'Edit' : 'View Only'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ShadowAiPage() {
  const [data, setData] = useState<{
    ai_services: Array<Record<string, unknown>>;
    by_classification: Array<{ classification: string; count: number }>;
    by_action?: Array<{ action: string; count: number }>;
    events: Array<Record<string, unknown>>;
  } | null>(null);

  useEffect(() => {
    apiFetch<typeof data>('/shadow-ai').then(setData);
  }, []);

  if (!data) return <div className="card">Loading Shadow AI Governance...</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Shadow AI Usage Governance</h2>
          <p>Tracks uploads and prompts sent to approved enterprise AI vs unapproved external AI tools</p>
        </div>
      </div>

      <div className="grid-4">
        {data.ai_services.map((s) => (
          <div key={String(s.dest_id)} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong style={{ fontSize: 14 }}>{String(s.name)}</strong>
              {s.approved ? <span className="badge badge-permitted">Approved</span> : <span className="badge badge-likely_violation">Unapproved</span>}
            </div>
            <div style={{ marginTop: 8, fontSize: 13 }}>Total Events: <strong>{String(s.total_events)}</strong></div>
            <div style={{ fontSize: 12, color: '#f87171' }}>Sensitive Unapproved: {String(s.unapproved_sensitive)}</div>
          </div>
        ))}
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <h3>AI Uploads &amp; Prompts by Data Classification</h3>
          <div style={{ display: 'flex', gap: 8, fontSize: 12 }}>
            {(data.by_action || []).map((b) => (
              <span key={b.action} className="badge badge-neutral">
                {b.action}: {b.count}
              </span>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={data.by_classification}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="classification" tick={{ fill: '#94a3b8' }} />
            <YAxis tick={{ fill: '#94a3b8' }} />
            <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
            <Bar dataKey="count" fill="#ef4444" name="AI Upload / Prompt Events" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="card" style={{ overflowX: 'auto' }}>
        <h3>Shadow AI Activity Log</h3>
        <table>
          <thead>
            <tr>
              <th>Activity</th>
              <th>Action</th>
              <th>Timestamp</th>
              <th>Actor</th>
              <th>Asset</th>
              <th>Classification</th>
              <th>AI Destination</th>
              <th>Policy</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {data.events.map((ev) => (
              <tr key={String(ev.activity_id)}>
                <td><strong>{String(ev.activity_id)}</strong></td>
                <td>
                  {ev.action === 'prompt' ? (
                    <span className="badge badge-needs_review" style={{ borderColor: '#a855f7', color: '#e9d5ff' }}>prompt</span>
                  ) : (
                    <code>{String(ev.action || 'upload')}</code>
                  )}
                </td>
                <td>{String(ev.timestamp)}</td>
                <td>{String(ev.actor_name)}</td>
                <td>{String(ev.asset_name)} ({String(ev.asset_id)})</td>
                <td>{String(ev.classification)}</td>
                <td>
                  {String(ev.destination_name)}{' '}
                  {!ev.approved && <span className="badge badge-likely_violation">Unapproved</span>}
                </td>
                <td>{String(ev.policy_id || '—')}</td>
                <td><StateBadge state={String(ev.decision_state)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function OwnershipPage() {
  const [data, setData] = useState<{ total_assets: number; unresolved_count: number; assets: Array<Record<string, unknown>> } | null>(null);

  useEffect(() => {
    apiFetch<typeof data>('/ownership').then(setData);
  }, []);

  if (!data) return <div className="card">Loading Data Ownership Catalog...</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Data Ownership &amp; Custodian Identification</h2>
          <p>Rule P-008: Missing or conflicting owners are explicitly labeled &quot;Unresolved&quot; and never invented</p>
        </div>
        <span className="badge badge-insufficient_evidence">Unresolved Assets: {data.unresolved_count} / {data.total_assets}</span>
      </div>

      <div className="card" style={{ overflowX: 'auto' }}>
        <table>
          <thead>
            <tr>
              <th>Asset ID</th>
              <th>Name</th>
              <th>Class</th>
              <th>Owner (P-008)</th>
              <th>Custodian</th>
              <th>Conflicts</th>
              <th>Storage Locations</th>
            </tr>
          </thead>
          <tbody>
            {data.assets.map((a) => {
              const isUnresolved = a.ownership_status !== 'resolved';
              const conflicts = a.conflicting_sources as string[];
              const locs = a.all_locations as string[];
              return (
                <tr key={String(a.asset_id)}>
                  <td><strong>{String(a.asset_id)}</strong></td>
                  <td>{String(a.name)}</td>
                  <td>{String(a.classification)}</td>
                  <td>
                    {isUnresolved ? (
                      <span className="badge badge-insufficient_evidence">Unresolved ({String(a.ownership_status).replace('unresolved_', '')})</span>
                    ) : (
                      <span style={{ color: '#34d399' }}>{String(a.owner_display)}</span>
                    )}
                  </td>
                  <td>{String(a.custodian_display)}</td>
                  <td style={{ fontSize: 12, color: '#fbbf24' }}>
                    {conflicts.length > 0 ? conflicts.join(' vs ') : '—'}
                  </td>
                  <td>
                    {locs.join(', ')}{' '}
                    {Boolean(a.duplicate_exposed) && (
                      <span className="badge badge-needs_review">{locs.length} locations (P-010)</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
