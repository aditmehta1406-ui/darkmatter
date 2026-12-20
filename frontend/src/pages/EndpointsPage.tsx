import { useEffect, useState } from 'react';
import { Monitor, KeyRound, ShieldOff, RefreshCw, Ban, Power, Copy } from 'lucide-react';
import { apiFetch } from '../api';

interface EndpointRow {
  endpoint_id: string;
  org_id: string;
  org_name: string;
  device_name: string;
  hostname: string;
  os_version: string;
  agent_version: string;
  enrolled_user: string | null;
  enrolled_employee_id: string | null;
  status: string;
  monitoring_status: string;
  sync_status: string;
  credential_prefix: string;
  last_seen_at: string | null;
  last_sync_at: string | null;
  enrolled_at: string | null;
  revoked_at: string | null;
  revoked_by: string | null;
  revoke_reason: string | null;
  ip_address: string | null;
}

interface EndpointDetail extends EndpointRow {
  heartbeats: Array<{
    id: number;
    recorded_at: string | null;
    monitoring_status: string;
    sync_status: string;
    queue_depth: number;
    agent_version: string;
    collector_states: Record<string, string>;
    last_error: string | null;
  }>;
  telemetry_summary: {
    total_received: number;
    accepted: number;
    duplicates_or_rejected: number;
  };
}

interface EnrollmentTokenRow {
  token_id: string;
  org_id: string;
  token_prefix: string;
  intended_device_name: string | null;
  created_by: string;
  created_at: string | null;
  expires_at: string | null;
  used_by_endpoint_id: string | null;
  status: string;
}

interface EndpointActivityRow {
  activity_id: string;
  timestamp: string;
  action: string | null;
  asset_id: string | null;
  destination: string | null;
  process_name: string | null;
  file_path: string | null;
  collection_source: string | null;
  decision_state: string;
}

export function EndpointsPage({
  userRole,
  onInspectEndpointActivities,
}: {
  userRole: string;
  onInspectEndpointActivities: (endpointId: string) => void;
}) {
  const [endpoints, setEndpoints] = useState<EndpointRow[]>([]);
  const [tokens, setTokens] = useState<EnrollmentTokenRow[]>([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState<EndpointDetail | null>(null);
  const [epActivities, setEpActivities] = useState<EndpointActivityRow[]>([]);

  const [intendedDevice, setIntendedDevice] = useState('');
  const [expiresHours, setExpiresHours] = useState(24);
  const [issuedToken, setIssuedToken] = useState<string | null>(null);
  const [actionReason, setActionReason] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = userRole === 'admin';

  function loadAll() {
    const params = new URLSearchParams();
    if (search.trim()) params.set('search', search.trim());
    if (statusFilter) params.set('status', statusFilter);

    apiFetch<{ endpoints: EndpointRow[] }>(`/endpoints?${params.toString()}`)
      .then((res) => setEndpoints(res.endpoints))
      .catch((e) => setError((e as Error).message));

    if (userRole !== 'read_only') {
      apiFetch<{ tokens: EnrollmentTokenRow[] }>('/endpoints/enrollment-tokens')
        .then((res) => setTokens(res.tokens))
        .catch(() => {});
    }
  }

  useEffect(() => {
    loadAll();
  }, [statusFilter]);

  async function openDetail(epId: string) {
    setError(null);
    try {
      const [det, acts] = await Promise.all([
        apiFetch<EndpointDetail>(`/endpoints/${epId}`),
        apiFetch<{ items: EndpointActivityRow[] }>(`/endpoints/${epId}/activities`),
      ]);
      setSelected(det);
      setEpActivities(acts.items);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleGenerateToken(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMsg(null);
    setIssuedToken(null);
    try {
      const res = await apiFetch<{ enrollment_token: string; token_id: string; expires_at: string }>(
        '/endpoints/enrollment-tokens',
        {
          method: 'POST',
          body: JSON.stringify({
            intended_device_name: intendedDevice.trim() || null,
            expires_hours: Number(expiresHours),
          }),
        }
      );
      setIssuedToken(res.enrollment_token);
      setMsg(`Enrollment token ${res.token_id} issued (single-use, expires ${res.expires_at}). Copy it now; it will not be shown again.`);
      setIntendedDevice('');
      loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function handleEndpointAction(epId: string, action: 'disable' | 'enable' | 'revoke') {
    setError(null);
    setMsg(null);
    try {
      await apiFetch(`/endpoints/${epId}/${action}`, {
        method: 'POST',
        body: JSON.stringify({ reason: actionReason.trim() || `Administrator ${action}` }),
      });
      setMsg(`Endpoint ${epId} ${action}d successfully.`);
      setActionReason('');
      loadAll();
      await openDetail(epId);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const badgeStyle = (st: string) => {
    if (st === 'active' || st === 'healthy' || st === 'synced' || st === 'available') return 'badge badge-permitted';
    if (st === 'revoked' || st === 'error' || st === 'unavailable') return 'badge badge-violation';
    if (st === 'disabled' || st === 'offline' || st === 'degraded' || st === 'pending') return 'badge badge-review';
    return 'badge badge-neutral';
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h2><Monitor size={20} style={{ verticalAlign: 'middle', marginRight: 8 }} />Endpoint Fleet &amp; Enrollment Management</h2>
          <p>Issue single-use enrollment tokens, monitor agent health and sync telemetry, and disable or revoke Windows endpoints</p>
        </div>
        <button className="btn btn-secondary btn-sm" onClick={loadAll}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {msg && <div className="alert-success">{msg}</div>}
      {error && <div className="alert-error">{error}</div>}

      {isAdmin && (
        <div className="card" style={{ marginBottom: 18 }}>
          <h3><KeyRound size={16} style={{ verticalAlign: 'middle', marginRight: 6 }} />Generate Endpoint Enrollment Token</h3>
          <form onSubmit={handleGenerateToken} style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <input
              className="input"
              placeholder="Intended Device Name (e.g., LAPTOP-FIN-02)"
              value={intendedDevice}
              onChange={(e) => setIntendedDevice(e.target.value)}
              style={{ flex: '1 1 240px' }}
            />
            <select className="input" value={expiresHours} onChange={(e) => setExpiresHours(Number(e.target.value))}>
              <option value={1}>Valid 1 hour</option>
              <option value={24}>Valid 24 hours</option>
              <option value={72}>Valid 72 hours</option>
            </select>
            <button type="submit" className="btn btn-primary btn-sm">Generate Single-Use Token</button>
          </form>

          {issuedToken && (
            <div style={{ marginTop: 12, padding: 12, background: '#0f172a', borderRadius: 8, border: '1px solid #3b82f6', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <code style={{ color: '#60a5fa', fontSize: 13.5, wordBreak: 'break-all' }}>{issuedToken}</code>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigator.clipboard?.writeText(issuedToken)}
              >
                <Copy size={13} /> Copy
              </button>
            </div>
          )}

          {tokens.length > 0 && (
            <div style={{ marginTop: 12, overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Token ID</th>
                    <th>Prefix</th>
                    <th>Intended Device</th>
                    <th>Created By</th>
                    <th>Expires</th>
                    <th>Status</th>
                    <th>Enrolled Endpoint</th>
                  </tr>
                </thead>
                <tbody>
                  {tokens.slice(0, 8).map((t) => (
                    <tr key={t.token_id}>
                      <td><code>{t.token_id}</code></td>
                      <td><code>{t.token_prefix}...</code></td>
                      <td>{t.intended_device_name || 'Any'}</td>
                      <td>{t.created_by}</td>
                      <td style={{ fontSize: 11.5 }}>{t.expires_at}</td>
                      <td><span className={badgeStyle(t.status)}>{t.status}</span></td>
                      <td>{t.used_by_endpoint_id || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <div className="card" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
          <input
            className="input"
            placeholder="Search endpoint ID, device, hostname, user, OS..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadAll()}
            style={{ flex: '1 1 260px' }}
          />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Endpoint States</option>
            <option value="active">Active</option>
            <option value="offline">Offline</option>
            <option value="disabled">Disabled</option>
            <option value="revoked">Revoked</option>
          </select>
          <button className="btn btn-primary btn-sm" onClick={loadAll}>Apply</button>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Endpoint ID</th>
                <th>Device / Hostname</th>
                <th>User</th>
                <th>OS &amp; Agent</th>
                <th>Status</th>
                <th>Monitoring</th>
                <th>Sync</th>
                <th>Last Seen (UTC)</th>
              </tr>
            </thead>
            <tbody>
              {endpoints.map((ep) => (
                <tr key={ep.endpoint_id} className="clickable" onClick={() => openDetail(ep.endpoint_id)}>
                  <td><strong>{ep.endpoint_id}</strong></td>
                  <td>
                    <div>{ep.device_name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>{ep.hostname} · {ep.ip_address || 'LAN'}</div>
                  </td>
                  <td>{ep.enrolled_user || '—'}</td>
                  <td>
                    <div style={{ fontSize: 12 }}>{ep.os_version}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>v{ep.agent_version}</div>
                  </td>
                  <td><span className={badgeStyle(ep.status)}>{ep.status}</span></td>
                  <td><span className={badgeStyle(ep.monitoring_status)}>{ep.monitoring_status}</span></td>
                  <td><span className={badgeStyle(ep.sync_status)}>{ep.sync_status}</span></td>
                  <td style={{ fontSize: 11.5 }}>{ep.last_seen_at || 'Never'}</td>
                </tr>
              ))}
              {endpoints.length === 0 && (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: '#94a3b8', padding: 24 }}>
                    No endpoints enrolled yet. Generate an enrollment token above and enroll a Windows endpoint.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 14 }}>
            <div>
              <h3 style={{ margin: 0 }}>{selected.device_name} ({selected.endpoint_id})</h3>
              <div style={{ fontSize: 12.5, color: '#94a3b8', marginTop: 4 }}>
                Org: {selected.org_name} | User: {selected.enrolled_user || '—'} | Accepted Events: {selected.telemetry_summary.accepted} | Rejected/Dup: {selected.telemetry_summary.duplicates_or_rejected}
              </div>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => onInspectEndpointActivities(selected.endpoint_id)}
              >
                Open in Activity Explorer
              </button>
              {isAdmin && selected.status !== 'revoked' && (
                <>
                  {selected.status !== 'disabled' ? (
                    <button className="btn btn-secondary btn-sm" onClick={() => handleEndpointAction(selected.endpoint_id, 'disable')}>
                      <ShieldOff size={13} /> Disable
                    </button>
                  ) : (
                    <button className="btn btn-primary btn-sm" onClick={() => handleEndpointAction(selected.endpoint_id, 'enable')}>
                      <Power size={13} /> Re-Enable
                    </button>
                  )}
                  <button className="btn btn-danger btn-sm" onClick={() => handleEndpointAction(selected.endpoint_id, 'revoke')}>
                    <Ban size={13} /> Revoke Endpoint
                  </button>
                </>
              )}
            </div>
          </div>

          {isAdmin && selected.status !== 'revoked' && (
            <input
              className="input"
              placeholder="Optional reason for disable / revoke audit record..."
              value={actionReason}
              onChange={(e) => setActionReason(e.target.value)}
              style={{ width: '100%', marginBottom: 12 }}
            />
          )}

          <div className="grid-2">
            <div>
              <h4 style={{ marginTop: 0 }}>Recent Heartbeats</h4>
              <table>
                <thead>
                  <tr>
                    <th>Time (UTC)</th>
                    <th>Monitoring</th>
                    <th>Queue</th>
                    <th>Collectors</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.heartbeats.slice(0, 8).map((h) => (
                    <tr key={h.id}>
                      <td style={{ fontSize: 11 }}>{h.recorded_at}</td>
                      <td>{h.monitoring_status}</td>
                      <td>{h.queue_depth}</td>
                      <td style={{ fontSize: 11 }}>
                        {Object.entries(h.collector_states).map(([k, v]) => `${k}:${v}`).join(', ')}
                      </td>
                    </tr>
                  ))}
                  {selected.heartbeats.length === 0 && (
                    <tr><td colSpan={4} style={{ color: '#94a3b8' }}>No heartbeats recorded yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>

            <div>
              <h4 style={{ marginTop: 0 }}>Recent Endpoint Telemetry</h4>
              <table>
                <thead>
                  <tr>
                    <th>Activity</th>
                    <th>Action / Process</th>
                    <th>Path / Destination</th>
                    <th>Decision</th>
                  </tr>
                </thead>
                <tbody>
                  {epActivities.slice(0, 8).map((a) => (
                    <tr key={a.activity_id}>
                      <td style={{ fontSize: 11 }}><code>{a.activity_id}</code></td>
                      <td style={{ fontSize: 11.5 }}>{a.action} {a.process_name ? `(${a.process_name})` : ''}</td>
                      <td style={{ fontSize: 11 }}>{a.file_path || a.destination || '—'}</td>
                      <td><span className={badgeStyle(a.decision_state === 'likely_violation' ? 'revoked' : a.decision_state === 'permitted' ? 'active' : 'offline')}>{a.decision_state}</span></td>
                    </tr>
                  ))}
                  {epActivities.length === 0 && (
                    <tr><td colSpan={4} style={{ color: '#94a3b8' }}>No telemetry events ingested from this endpoint yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
