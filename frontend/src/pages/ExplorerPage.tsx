import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { apiFetch } from '../api';
import { ActivityItem, InvestigationDrawer } from '../components/InvestigationDrawer';
import { StateBadge } from '../components/StateBadge';

interface Props {
  initialStateFilter?: string;
  initialEndpointFilter?: string;
  userRole: string;
  onOpenCasesTab: () => void;
}

export function ExplorerPage({ initialStateFilter = '', initialEndpointFilter = '', userRole, onOpenCasesTab }: Props) {
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<ActivityItem | null>(null);

  const [search, setSearch] = useState('');
  const [stateFilter, setStateFilter] = useState(initialStateFilter);
  const [dataSourceFilter, setDataSourceFilter] = useState('');
  const [endpointFilter, setEndpointFilter] = useState(initialEndpointFilter);
  const [actionFilter, setActionFilter] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [userFilter, setUserFilter] = useState('');
  const [assetFilter, setAssetFilter] = useState('');
  const [destFilter, setDestFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  useEffect(() => {
    setStateFilter(initialStateFilter);
  }, [initialStateFilter]);

  useEffect(() => {
    setEndpointFilter(initialEndpointFilter);
  }, [initialEndpointFilter]);

  function loadActivities() {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (stateFilter) params.set('state', stateFilter);
    if (dataSourceFilter) params.set('data_source', dataSourceFilter);
    if (endpointFilter) params.set('endpoint_id', endpointFilter);
    if (actionFilter) params.set('action', actionFilter);
    if (deptFilter) params.set('department', deptFilter);
    if (userFilter) params.set('user', userFilter);
    if (assetFilter) params.set('asset', assetFilter);
    if (destFilter) params.set('destination', destFilter);
    if (dateFrom) params.set('date_from', dateFrom);
    if (dateTo) params.set('date_to', dateTo);

    apiFetch<{ total: number; items: ActivityItem[] }>(`/activities?${params.toString()}`)
      .then((res) => {
        setItems(res.items);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadActivities();
  }, [stateFilter, dataSourceFilter, endpointFilter, actionFilter, deptFilter]);

  async function openDetail(item: ActivityItem) {
    try {
      const detail = await apiFetch<ActivityItem>(`/activities/${item.activity_id}`);
      setSelected(detail);
    } catch {
      setSelected(item);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Searchable Activity Explorer</h2>
          <p>Click any activity row to inspect evidence, uncertainty, ownership, and six-question analysis</p>
        </div>
        <span className="badge badge-neutral">Showing {items.length} activities</span>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flex: '1 1 220px' }}>
            <Search size={15} color="#94a3b8" />
            <input
              className="input"
              style={{ width: '100%' }}
              placeholder="Search ID, actor, asset, destination, purpose..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && loadActivities()}
            />
          </div>
          <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
            <option value="">All Decision States</option>
            <option value="permitted">Permitted</option>
            <option value="likely_violation">Likely Violation</option>
            <option value="needs_review">Needs Review</option>
            <option value="insufficient_evidence">Insufficient Evidence</option>
          </select>
          <select value={dataSourceFilter} onChange={(e) => setDataSourceFilter(e.target.value)}>
            <option value="">All Data Sources</option>
            <option value="endpoint_telemetry">Live Endpoint Telemetry</option>
            <option value="seed_demo">Seed Demo Data</option>
            <option value="csv_import">CSV/JSON Imports</option>
          </select>
          <input className="input" style={{ width: 120 }} placeholder="Endpoint ID" value={endpointFilter} onChange={(e) => setEndpointFilter(e.target.value)} />
          <select value={actionFilter} onChange={(e) => setActionFilter(e.target.value)}>
            <option value="">All Actions</option>
            <option value="access">access</option>
            <option value="download">download</option>
            <option value="upload">upload</option>
            <option value="prompt">prompt</option>
            <option value="share">share</option>
            <option value="copy">copy</option>
            <option value="sync">sync</option>
            <option value="transfer">transfer</option>
          </select>
          <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
            <option value="">All Departments</option>
            <option value="DEPT-FIN">Finance &amp; Treasury</option>
            <option value="DEPT-ENG">Platform Engineering</option>
            <option value="DEPT-HR">People &amp; HR</option>
            <option value="DEPT-LEGAL">Legal &amp; Compliance</option>
            <option value="DEPT-OPS">IT Operations &amp; Security</option>
            <option value="DEPT-SALES">Enterprise Sales</option>
          </select>
          <input className="input" style={{ width: 110 }} placeholder="User/Actor" value={userFilter} onChange={(e) => setUserFilter(e.target.value)} />
          <input className="input" style={{ width: 110 }} placeholder="Asset" value={assetFilter} onChange={(e) => setAssetFilter(e.target.value)} />
          <input className="input" style={{ width: 120 }} placeholder="Destination" value={destFilter} onChange={(e) => setDestFilter(e.target.value)} />
          <input className="input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} title="From date" />
          <input className="input" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} title="To date" />
          <button className="btn btn-primary btn-sm" onClick={loadActivities}>Apply</button>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setSearch('');
              setStateFilter('');
              setDataSourceFilter('');
              setEndpointFilter('');
              setActionFilter('');
              setDeptFilter('');
              setUserFilter('');
              setAssetFilter('');
              setDestFilter('');
              setDateFrom('');
              setDateTo('');
              setTimeout(loadActivities, 0);
            }}
          >
            Reset
          </button>
        </div>
      </div>

      {error && <div className="alert-error">{error}</div>}

      <div className="card" style={{ overflowX: 'auto' }}>
        {loading ? (
          <div>Loading activities...</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>ID &amp; Source</th>
                <th>Timestamp (UTC)</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Asset (Class)</th>
                <th>Destination</th>
                <th>Size</th>
                <th>Policy</th>
                <th>Decision State</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.activity_id} className="clickable" onClick={() => openDetail(item)}>
                  <td>
                    <strong>{item.activity_id}</strong>
                    <div style={{ marginTop: 2 }}>
                      <span className={`badge ${item.data_source === 'endpoint_telemetry' ? 'badge-permitted' : 'badge-neutral'}`} style={{ fontSize: 10 }}>
                        {item.data_source === 'endpoint_telemetry' ? `LIVE (${item.device_name || item.endpoint_id})` : item.data_source === 'csv_import' ? 'IMPORT' : 'SEED DEMO'}
                      </span>
                    </div>
                  </td>
                  <td style={{ whiteSpace: 'nowrap', fontSize: 12 }}>{item.timestamp}</td>
                  <td>
                    <div>{item.actor_name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>{item.department_name}</div>
                  </td>
                  <td>
                    {item.action === 'prompt' ? (
                      <span className="badge badge-needs_review" style={{ borderColor: '#a855f7', color: '#e9d5ff' }}>prompt</span>
                    ) : (
                      <code>{item.action || 'missing'}</code>
                    )}
                  </td>
                  <td>
                    <div>{item.asset_name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>{item.asset_id || 'Missing'} · {item.classification}</div>
                  </td>
                  <td>{item.destination_name}</td>
                  <td style={{ whiteSpace: 'nowrap' }}>{item.bytes !== null ? `${(item.bytes / 1_000_000).toFixed(1)} MB` : 'N/A'}</td>
                  <td>{item.policy_id ? `${item.policy_id} v${item.policy_version}` : '—'}</td>
                  <td><StateBadge state={item.decision_state} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && (
        <InvestigationDrawer
          activity={selected}
          userRole={userRole}
          onClose={() => setSelected(null)}
          onCaseCreated={() => {
            setSelected(null);
            onOpenCasesTab();
          }}
        />
      )}
    </div>
  );
}
