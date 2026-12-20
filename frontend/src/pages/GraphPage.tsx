import { useEffect, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import { apiFetch } from '../api';

interface GraphNode {
  id: string;
  label: string;
  type: string;
  risk: string;
  extra: Record<string, unknown>;
}

interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
  source_record_id: string;
  source_table: string;
  metadata: Record<string, unknown>;
}

interface GraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
  duplicate_clusters: Array<{
    asset_id: string;
    asset_name: string;
    classification: string;
    sha256_hash: string;
    owner: string;
    location_count: number;
    locations: string[];
  }>;
}

export function GraphPage() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [stateFilter, setStateFilter] = useState('likely_violation');
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  useEffect(() => {
    const q = stateFilter ? `?state=${encodeURIComponent(stateFilter)}` : '';
    apiFetch<GraphPayload>(`/graph${q}`).then(setGraph);
  }, [stateFilter]);

  useEffect(() => {
    if (!graph || !containerRef.current) return;

    const elements = [
      ...graph.nodes.map((n) => ({
        data: { id: n.id, label: n.label, type: n.type, risk: n.risk, raw: n },
      })),
      ...graph.edges.map((e) => ({
        data: {
          id: e.id,
          source: e.source,
          target: e.target,
          label: `${e.relation} (${e.source_record_id})`,
          relation: e.relation,
          decision_state: String(e.metadata?.decision_state || ''),
          raw: e,
        },
      })),
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'font-size': 9,
            color: '#e2e8f0',
            'text-wrap': 'wrap',
            'text-max-width': '110px',
            'text-valign': 'bottom',
            'text-margin-y': 4,
            width: 28,
            height: 28,
            'background-color': '#3b82f6',
          },
        },
        { selector: 'node[type="employee"]', style: { 'background-color': '#3b82f6', shape: 'ellipse' } },
        { selector: 'node[type="department"]', style: { 'background-color': '#ec4899', shape: 'round-pentagon', width: 34, height: 34 } },
        { selector: 'node[type="vendor"]', style: { 'background-color': '#f97316', shape: 'diamond' } },
        { selector: 'node[type="asset"]', style: { 'background-color': '#10b981', shape: 'round-rectangle' } },
        { selector: 'node[type="endpoint"]', style: { 'background-color': '#06b6d4', shape: 'hexagon' } },
        { selector: 'node[type="destination"]', style: { 'background-color': '#8b5cf6', shape: 'hexagon' } },
        { selector: 'node[type="destination"][risk="critical"]', style: { 'background-color': '#ef4444' } },
        { selector: 'node[type="location"]', style: { 'background-color': '#64748b', shape: 'rectangle' } },
        {
          selector: 'edge',
          style: {
            width: 2,
            'line-color': '#475569',
            'target-arrow-color': '#475569',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
          },
        },
        {
          selector: 'edge[decision_state="likely_violation"]',
          style: { 'line-color': '#ef4444', 'target-arrow-color': '#ef4444', width: 2.5 },
        },
        {
          selector: 'edge[relation="asset_location"]',
          style: { 'line-color': '#f59e0b', 'target-arrow-color': '#f59e0b', 'line-style': 'dashed' },
        },
        {
          selector: 'edge[relation="vendor_access"]',
          style: { 'line-color': '#fb923c', 'target-arrow-color': '#fb923c' },
        },
        {
          selector: 'edge[relation="department_membership"]',
          style: { 'line-color': '#ec4899', 'target-arrow-color': '#ec4899', 'line-style': 'dotted' },
        },
        {
          selector: 'edge[relation="department_stewardship"]',
          style: { 'line-color': '#34d399', 'target-arrow-color': '#34d399', 'line-style': 'dotted' },
        },
        {
          selector: 'edge[relation="department_activity"]',
          style: { 'line-color': '#c084fc', 'target-arrow-color': '#c084fc' },
        },
      ],
      layout: {
        name: 'cose',
        animate: false,
        nodeRepulsion: () => 9000,
        idealEdgeLength: () => 110,
      },
    });

    cy.on('tap', 'edge', (evt) => {
      const data = evt.target.data('raw') as GraphEdge;
      setSelectedEdge(data);
      setSelectedNode(null);
    });
    cy.on('tap', 'node', (evt) => {
      const data = evt.target.data('raw') as GraphNode;
      setSelectedNode(data);
      setSelectedEdge(null);
    });

    return () => cy.destroy();
  }, [graph]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Data Movement Graph &amp; Risk Propagation</h2>
          <p>Edges strictly derived from recorded activity, ownership, department_membership, vendor_access, and asset_location rows — click any node or edge to inspect evidence</p>
        </div>
        <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
          <option value="likely_violation">Violations + Structural Edges</option>
          <option value="needs_review">Needs Review + Structural Edges</option>
          <option value="insufficient_evidence">Insufficient Evidence + Structural</option>
          <option value="">All Recorded Edges</option>
        </select>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: '2fr 1fr' }}>
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div ref={containerRef} style={{ width: '100%', height: 470, background: '#090e1a' }} />
        </div>

        <div className="card">
          <h3>Evidence &amp; Lineage Inspector</h3>
          {selectedEdge ? (
            <div style={{ fontSize: 13, display: 'grid', gap: 6 }}>
              <div><strong>Edge ID:</strong> {selectedEdge.id}</div>
              <div><strong>Relation:</strong> <code>{selectedEdge.relation}</code></div>
              <div><strong>From → To:</strong> {selectedEdge.source} → {selectedEdge.target}</div>
              <div><strong>Source Table:</strong> <code>{selectedEdge.source_table}</code></div>
              <div>
                <strong>Source Record ID:</strong>{' '}
                <span className="badge badge-permitted">{selectedEdge.source_record_id}</span>
              </div>
              <pre style={{ background: '#0f172a', padding: 10, borderRadius: 6, fontSize: 11, overflowX: 'auto' }}>
                {JSON.stringify(selectedEdge.metadata, null, 2)}
              </pre>
            </div>
          ) : selectedNode ? (
            <div style={{ fontSize: 13, display: 'grid', gap: 6 }}>
              <div><strong>Node ID:</strong> {selectedNode.id}</div>
              <div><strong>Type:</strong> <code>{selectedNode.type}</code></div>
              <div><strong>Risk:</strong> {selectedNode.risk}</div>
              <pre style={{ background: '#0f172a', padding: 10, borderRadius: 6, fontSize: 11, overflowX: 'auto' }}>
                {JSON.stringify(selectedNode.extra, null, 2)}
              </pre>
            </div>
          ) : (
            <p style={{ fontSize: 13, color: '#94a3b8' }}>
              Click any node or edge in the graph to view its recorded source table and <code>source_record_id</code>.
              Zero inferred or synthetic edges are generated.
            </p>
          )}

          <div style={{ marginTop: 18, borderTop: '1px solid #334155', paddingTop: 12, fontSize: 12, color: '#94a3b8' }}>
            <div>Blue Circle = Employee · Pink Pentagon = Department</div>
            <div>Orange Diamond = Vendor · Cyan Hex = Endpoint</div>
            <div>Green Rect = Data Asset · Red/Purple Hex = Destination</div>
            <div>Gray Square = Storage Location (Dashed = Asset Location)</div>
          </div>
        </div>
      </div>

      {graph && (
        <div className="card">
          <h3>Duplicate Asset Hash Risk Propagation (&gt;2 Locations, Rule P-010)</h3>
          <table>
            <thead>
              <tr>
                <th>Asset</th>
                <th>Classification</th>
                <th>Authoritative Owner</th>
                <th>SHA-256 Prefix</th>
                <th>Location Count</th>
                <th>Correlated Storage Locations</th>
              </tr>
            </thead>
            <tbody>
              {graph.duplicate_clusters.map((c) => (
                <tr key={c.asset_id}>
                  <td><strong>{c.asset_name}</strong> ({c.asset_id})</td>
                  <td>{c.classification}</td>
                  <td>{c.owner}</td>
                  <td><code>{c.sha256_hash.slice(0, 16)}...</code></td>
                  <td><span className="badge badge-needs_review">{c.location_count} locations</span></td>
                  <td>{c.locations.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
