import { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  CartesianGrid,
  Legend,
} from 'recharts';
import { apiFetch } from '../api';

export interface DashboardSummary {
  total_activities: number;
  real_telemetry_count?: number;
  seed_demo_count?: number;
  csv_import_count?: number;
  endpoint_stats?: {
    total: number;
    active: number;
    offline: number;
    disabled: number;
    revoked: number;
    healthy_monitoring: number;
  };
  by_state: Record<string, number>;
  by_category: Array<{ category: string; count: number }>;
  by_department: Array<{
    department: string;
    total: number;
    permitted: number;
    likely_violation: number;
    needs_review: number;
    insufficient_evidence: number;
  }>;
  external_destinations: Array<{
    dest_id: string;
    name: string;
    type: string;
    approved: boolean;
    total: number;
    violations: number;
  }>;
  vendor_exposure: Array<{
    vendor_id: string;
    name: string;
    contract_end: string;
    dsa_flag: boolean;
    events: number;
    violations: number;
  }>;
  open_cases: number;
  closed_cases: number;
  total_cases: number;
  remediation_trend: Array<{
    date: string;
    permitted: number;
    likely_violation: number;
    needs_review: number;
    insufficient_evidence: number;
  }>;
}

const STATE_COLORS: Record<string, string> = {
  permitted: '#10b981',
  likely_violation: '#ef4444',
  needs_review: '#f59e0b',
  insufficient_evidence: '#8b5cf6',
};

export function DashboardPage({ onNavigateState }: { onNavigateState: (state: string) => void }) {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DashboardSummary>('/dashboard/summary')
      .then(setSummary)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="alert-error">{error}</div>;
  if (!summary) return <div className="card">Loading Executive Dashboard...</div>;

  const pieData = Object.entries(summary.by_state).map(([name, value]) => ({ name, value }));

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Executive Governance Dashboard</h2>
          <p>Real-time telemetry summary computed from live DB decisions — totals match Activity Explorer</p>
        </div>
        <span className="badge badge-neutral">Total Activities: {summary.total_activities}</span>
      </div>

      <div className="grid-4">
        <div className="card" style={{ cursor: 'pointer' }} onClick={() => onNavigateState('')}>
          <div className="kpi-label">Total Activities</div>
          <div className="kpi-value">{summary.total_activities}</div>
        </div>
        <div className="card" style={{ cursor: 'pointer', borderColor: '#10b98155' }} onClick={() => onNavigateState('permitted')}>
          <div className="kpi-label">Permitted</div>
          <div className="kpi-value" style={{ color: '#34d399' }}>{summary.by_state.permitted || 0}</div>
        </div>
        <div className="card" style={{ cursor: 'pointer', borderColor: '#ef444455' }} onClick={() => onNavigateState('likely_violation')}>
          <div className="kpi-label">Likely Violations</div>
          <div className="kpi-value" style={{ color: '#f87171' }}>{summary.by_state.likely_violation || 0}</div>
        </div>
        <div className="card" style={{ cursor: 'pointer', borderColor: '#f59e0b55' }} onClick={() => onNavigateState('needs_review')}>
          <div className="kpi-label">Needs Review</div>
          <div className="kpi-value" style={{ color: '#fbbf24' }}>{summary.by_state.needs_review || 0}</div>
        </div>
        <div className="card" style={{ cursor: 'pointer', borderColor: '#8b5cf655' }} onClick={() => onNavigateState('insufficient_evidence')}>
          <div className="kpi-label">Insufficient Evidence</div>
          <div className="kpi-value" style={{ color: '#c4b5fd' }}>{summary.by_state.insufficient_evidence || 0}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Open Governance Cases</div>
          <div className="kpi-value" style={{ color: '#60a5fa' }}>{summary.open_cases}</div>
          <div style={{ fontSize: 11, color: '#94a3b8' }}>Closed: {summary.closed_cases} / Total: {summary.total_cases}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Enrolled Endpoints (Active / Offline)</div>
          <div className="kpi-value" style={{ color: '#38bdf8' }}>
            {summary.endpoint_stats?.active ?? 0} / {summary.endpoint_stats?.offline ?? 0}
          </div>
          <div style={{ fontSize: 11, color: '#94a3b8' }}>
            Healthy: {summary.endpoint_stats?.healthy_monitoring ?? 0} | Revoked: {summary.endpoint_stats?.revoked ?? 0}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Live Telemetry vs. Seed Demo</div>
          <div className="kpi-value" style={{ color: '#22d3ee' }}>{summary.real_telemetry_count ?? 0}</div>
          <div style={{ fontSize: 11, color: '#94a3b8' }}>
            Seed Demo: {summary.seed_demo_count ?? 0} | Imports: {summary.csv_import_count ?? 0}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>Decision State Distribution</h3>
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie data={pieData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label>
                {pieData.map((entry) => (
                  <Cell key={entry.name} fill={STATE_COLORS[entry.name] || '#64748b'} />
                ))}
              </Pie>
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Department Risk &amp; Violation Breakdown</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={summary.by_department}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="department" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
              <Legend />
              <Bar dataKey="permitted" stackId="a" fill="#10b981" name="Permitted" />
              <Bar dataKey="needs_review" stackId="a" fill="#f59e0b" name="Needs Review" />
              <Bar dataKey="likely_violation" stackId="a" fill="#ef4444" name="Likely Violation" />
              <Bar dataKey="insufficient_evidence" stackId="a" fill="#8b5cf6" name="Insufficient" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>Data Classification Categories</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={summary.by_category}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="category" tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
              <Bar dataKey="count" fill="#3b82f6" name="Activity Count" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Daily Activity &amp; Policy Trend</h3>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={summary.remediation_trend}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', color: '#f1f5f9' }} />
              <Legend />
              <Line type="monotone" dataKey="permitted" stroke="#10b981" name="Permitted" />
              <Line type="monotone" dataKey="likely_violation" stroke="#ef4444" name="Violations" />
              <Line type="monotone" dataKey="needs_review" stroke="#f59e0b" name="Needs Review" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>External Destination Exposure</h3>
          <table>
            <thead>
              <tr>
                <th>Destination</th>
                <th>Type</th>
                <th>Approved</th>
                <th>Events</th>
                <th>Violations</th>
              </tr>
            </thead>
            <tbody>
              {summary.external_destinations.map((d) => (
                <tr key={d.dest_id}>
                  <td>{d.name}</td>
                  <td>{d.type}</td>
                  <td>{d.approved ? <span className="badge badge-permitted">Yes</span> : <span className="badge badge-likely_violation">No</span>}</td>
                  <td>{d.total}</td>
                  <td>{d.violations}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Third-Party Vendor Exposure</h3>
          <table>
            <thead>
              <tr>
                <th>Vendor</th>
                <th>Contract End</th>
                <th>DSA</th>
                <th>Events</th>
                <th>Violations</th>
              </tr>
            </thead>
            <tbody>
              {summary.vendor_exposure.map((v) => (
                <tr key={v.vendor_id}>
                  <td>{v.name}</td>
                  <td>{v.contract_end}</td>
                  <td>{v.dsa_flag ? 'Signed' : 'Missing'}</td>
                  <td>{v.events}</td>
                  <td>{v.violations}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
