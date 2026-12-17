import { useEffect, useState } from 'react';
import { Download, Upload, Shield, UserPlus } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';

interface AuditItem {
  id: number;
  timestamp: string;
  who: string;
  role: string;
  what: string;
  object_type: string;
  object_id: string;
  after_json: unknown;
}

interface ManagedUser {
  username: string;
  display_name: string;
  role: string;
  department_id: string | null;
  active: boolean;
}

export function ReportsOpsPage({ userRole }: { userRole: string }) {
  const [logs, setLogs] = useState<AuditItem[]>([]);
  const [retentionDays, setRetentionDays] = useState(90);
  const [recentImports, setRecentImports] = useState<Array<Record<string, unknown>>>([]);
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [newUsername, setNewUsername] = useState('');
  const [newDisplayName, setNewDisplayName] = useState('');
  const [newRole, setNewRole] = useState<'analyst' | 'reviewer' | 'read_only' | 'admin'>('analyst');
  const [newPassword, setNewPassword] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  function loadAll() {
    apiFetch<{ items: AuditItem[] }>('/audit-logs?limit=100').then((r) => setLogs(r.items)).catch(() => {});
    apiFetch<{ retention_days: number; recent_imports: Array<Record<string, unknown>> }>('/activities/retention')
      .then((r) => {
        setRetentionDays(r.retention_days);
        setRecentImports(r.recent_imports);
      })
      .catch(() => {});
    if (userRole === 'admin') {
      apiFetch<ManagedUser[]>('/auth/users').then((r) => setUsers(r)).catch(() => {});
    }
  }

  useEffect(() => {
    loadAll();
  }, [userRole]);

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      const created = await apiFetch<ManagedUser>('/auth/users', {
        method: 'POST',
        body: JSON.stringify({
          username: newUsername,
          display_name: newDisplayName,
          role: newRole,
          password: newPassword,
        }),
      });
      setMsg(`Created user '${created.username}' with role '${created.role}'.`);
      setNewUsername('');
      setNewDisplayName('');
      setNewPassword('');
      loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function handleToggleUser(u: ManagedUser) {
    setError(null);
    setMsg(null);
    try {
      await apiFetch<ManagedUser>(`/auth/users/${encodeURIComponent(u.username)}`, {
        method: 'PATCH',
        body: JSON.stringify({ active: !u.active }),
      });
      setMsg(`Updated user '${u.username}' status.`);
      loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function handleUpload() {
    if (!selectedFile) return;
    setError(null);
    setMsg(null);
    const fd = new FormData();
    fd.append('file', selectedFile);
    try {
      const res = await apiFetch<{ import_summary: Record<string, unknown>; decision_counts: Record<string, number> }>('/activities/import', {
        method: 'POST',
        body: fd,
      });
      setMsg(`Imported ${res.import_summary.imported} rows (malformed: ${res.import_summary.malformed}, duplicates skipped: ${res.import_summary.duplicates_skipped}).`);
      setSelectedFile(null);
      loadAll();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleSaveRetention(purge: boolean) {
    setError(null);
    setMsg(null);
    try {
      const res = await apiFetch<{ retention_days: number; purged_count: number }>('/activities/retention', {
        method: 'PUT',
        body: JSON.stringify({ retention_days: retentionDays, purge_expired: purge }),
      });
      setMsg(`Retention policy updated to ${res.retention_days} days (purged ${res.purged_count} expired activities).`);
      loadAll();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Reports, Audit Log &amp; Safe Ingestion / Retention</h2>
          <p>Export executive summaries, inspect immutable audit trails, safely ingest CSV/JSON feeds, and manage retention</p>
        </div>
      </div>

      {msg && <div className="alert-success">{msg}</div>}
      {error && <div className="alert-error">{error}</div>}

      <div className="grid-2">
        <div className="card">
          <h3>Executive Summary Reports</h3>
          <p style={{ fontSize: 13, color: '#94a3b8' }}>
            Generate downloadable governance summaries (PDF, DOCX, HTML) with lab-only watermark and current DB metrics. Every export is logged.
          </p>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn btn-primary" onClick={() => apiDownload('/reports/executive?format=pdf', 'darkmatter_executive_summary.pdf')}>
              <Download size={15} /> Export Executive PDF
            </button>
            <button className="btn btn-secondary" onClick={() => apiDownload('/reports/executive?format=docx', 'darkmatter_executive_summary.docx')}>
              <Download size={15} /> Export Executive DOCX
            </button>
            <button className="btn btn-secondary" onClick={() => apiDownload('/reports/executive?format=html', 'darkmatter_executive_summary.html')}>
              <Download size={15} /> Export Executive HTML
            </button>
          </div>
        </div>

        <div className="card">
          <h3>Safe Activity Ingestion &amp; Retention</h3>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12 }}>
            <input
              type="file"
              accept=".csv,.json"
              disabled={userRole === 'read_only'}
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            />
            <button className="btn btn-primary btn-sm" disabled={!selectedFile || userRole === 'read_only'} onClick={handleUpload}>
              <Upload size={14} /> Upload &amp; Evaluate
            </button>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', borderTop: '1px solid #334155', paddingTop: 12 }}>
            <Shield size={15} color="#60a5fa" />
            <span style={{ fontSize: 13 }}>Retention (days):</span>
            <input
              className="input"
              type="number"
              min={1}
              max={3650}
              style={{ width: 90 }}
              disabled={userRole !== 'admin'}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
            />
            <button className="btn btn-secondary btn-sm" disabled={userRole !== 'admin'} onClick={() => handleSaveRetention(false)}>
              Save Policy
            </button>
            <button className="btn btn-danger btn-sm" disabled={userRole !== 'admin'} onClick={() => handleSaveRetention(true)}>
              Save &amp; Purge Expired
            </button>
          </div>
        </div>
      </div>

      {userRole === 'admin' && (
        <div className="card" style={{ marginBottom: 18 }}>
          <h3><UserPlus size={16} style={{ verticalAlign: 'middle', marginRight: 6 }} />Administrator User Management</h3>
          <form
            onSubmit={handleCreateUser}
            style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14 }}
          >
            <input
              className="input"
              placeholder="Username"
              required
              minLength={3}
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              style={{ flex: '1 1 140px' }}
            />
            <input
              className="input"
              placeholder="Display Name"
              required
              minLength={2}
              value={newDisplayName}
              onChange={(e) => setNewDisplayName(e.target.value)}
              style={{ flex: '1 1 180px' }}
            />
            <select
              className="input"
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as 'analyst' | 'reviewer' | 'read_only' | 'admin')}
              style={{ width: 150 }}
            >
              <option value="analyst">analyst</option>
              <option value="reviewer">reviewer</option>
              <option value="read_only">read_only</option>
              <option value="admin">admin</option>
            </select>
            <input
              className="input"
              type="password"
              placeholder="Password (min 10 chars)"
              required
              minLength={10}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              style={{ flex: '1 1 180px' }}
            />
            <button className="btn btn-primary btn-sm" type="submit">
              Create User
            </button>
          </form>

          <table>
            <thead>
              <tr>
                <th>Username</th>
                <th>Display Name</th>
                <th>Role</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.username}>
                  <td><code>{u.username}</code></td>
                  <td>{u.display_name}</td>
                  <td><span className="badge badge-neutral">{u.role}</span></td>
                  <td>{u.active ? 'Active' : 'Disabled'}</td>
                  <td>
                    <button className="btn btn-secondary btn-sm" type="button" onClick={() => handleToggleUser(u)}>
                      {u.active ? 'Disable' : 'Enable'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="card" style={{ marginBottom: 18, overflowX: 'auto' }}>
        <h3>Raw Import Staging Log (Separated from Normalized Activities)</h3>
        <table>
          <thead>
            <tr>
              <th>Raw ID</th>
              <th>Batch</th>
              <th>Filename</th>
              <th>Parse Status</th>
              <th>Imported By</th>
              <th>Detail</th>
            </tr>
          </thead>
          <tbody>
            {recentImports.slice(0, 10).map((r) => (
              <tr key={String(r.raw_id)}>
                <td><code>{String(r.raw_id)}</code></td>
                <td>{String(r.batch_id)}</td>
                <td>{String(r.source_filename)}</td>
                <td><span className="badge badge-neutral">{String(r.parse_status)}</span></td>
                <td>{String(r.imported_by)}</td>
                <td style={{ fontSize: 12, color: '#94a3b8' }}>{String(r.error_detail || 'OK')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card" style={{ overflowX: 'auto' }}>
        <h3>Audit Log (Imports, Policy Edits, Decisions, Overrides, Views, Exports)</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Timestamp (UTC)</th>
              <th>Who (Role)</th>
              <th>Action</th>
              <th>Object</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td>{l.id}</td>
                <td style={{ fontSize: 12, whiteSpace: 'nowrap' }}>{l.timestamp}</td>
                <td><strong>{l.who}</strong> ({l.role})</td>
                <td><code>{l.what}</code></td>
                <td>{l.object_type}: {l.object_id}</td>
                <td style={{ fontSize: 11, color: '#94a3b8', maxWidth: 340, wordBreak: 'break-word' }}>
                  {l.after_json ? JSON.stringify(l.after_json) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
