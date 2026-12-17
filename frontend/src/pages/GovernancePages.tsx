import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { apiFetch } from '../api';
import { StateBadge } from '../components/StateBadge';

export function AccessMapPage() {
  const [data, setData] = useState<{ employees: Array<Record<string, unknown>> } | null>(null);
  const [onlyFlagged, setOnlyFlagged] = useState(false);

  useEffect(() => {
    apiFetch<{ employees: Array<Record<string, unknown>> }>('/access-map').then(setData);
  }, []);

  if (!data) return <div className="card">Loading Employee &amp; Department Access Map...</div>;

  const rows = onlyFlagged
    ? data.employees.filter((e) => Boolean(e.excessive_access) || Boolean(e.role_inconsistent) || Number(e.violations) > 0)
    : data.employees;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Employee &amp; Department Access Map</h2>
          <p>30 employees mapped across 6 departments and 8 roles with excessive access &amp; entitlement checks</p>
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
          <input type="checkbox" checked={onlyFlagged} onChange={(e) => setOnlyFlagged(e.target.checked)} />
          Show flagged / excessive access only
        </label>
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

export function ThirdPartyPage() {
  const [data, setData] = useState<{ vendors: Array<Record<string, unknown>> } | null>(null);

  useEffect(() => {
    apiFetch<{ vendors: Array<Record<string, unknown>> }>('/vendors').then(setData);
  }, []);

  if (!data) return <div className="card">Loading Third-Party Exposure...</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Third-Party Vendor Exposure &amp; Lifecycle Tracking</h2>
          <p>Contract windows, Data-Sharing Agreements (DSA), active extensions, and post-expiry access flags</p>
        </div>
      </div>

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
                  <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 3 }}>
                    Contract: {String(v.contract_start)} → {String(v.contract_end)} | Effective End: <strong>{String(v.effective_end)}</strong>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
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
                </div>
              </div>

              <div style={{ fontSize: 12, marginBottom: 10, color: '#cbd5e1' }}>
                <strong>Grants:</strong>{' '}
                {grants.map((g) => `${g.grant_id} (${g.asset_workspace}, revoked: ${g.revoked_on || 'NOT REVOKED'})`).join(' | ')}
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
    </div>
  );
}

export function ShadowAiPage() {
  const [data, setData] = useState<{
    ai_services: Array<Record<string, unknown>>;
    by_classification: Array<{ classification: string; count: number }>;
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
        <h3>AI Uploads by Data Classification</h3>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={data.by_classification}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="classification" tick={{ fill: '#94a3b8' }} />
            <YAxis tick={{ fill: '#94a3b8' }} />
            <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
            <Bar dataKey="count" fill="#ef4444" name="AI Upload Events" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="card" style={{ overflowX: 'auto' }}>
        <h3>Shadow AI Activity Log</h3>
        <table>
          <thead>
            <tr>
              <th>Activity</th>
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
