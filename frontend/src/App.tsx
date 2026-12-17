import { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Search,
  Users,
  Building2,
  Bot,
  Database,
  BookOpen,
  Share2,
  Briefcase,
  FileText,
  LogOut,
  ShieldCheck,
} from 'lucide-react';
import { apiFetch, AuthSession, getStoredSession, saveSession } from './api';
import { DashboardPage } from './pages/DashboardPage';
import { ExplorerPage } from './pages/ExplorerPage';
import { AccessMapPage, OwnershipPage, ShadowAiPage, ThirdPartyPage } from './pages/GovernancePages';
import { PoliciesPage } from './pages/PoliciesPage';
import { GraphPage } from './pages/GraphPage';
import { CasesPage } from './pages/CasesPage';
import { ReportsOpsPage } from './pages/ReportsOpsPage';

type TabKey =
  | 'dashboard'
  | 'explorer'
  | 'access'
  | 'vendors'
  | 'shadow-ai'
  | 'ownership'
  | 'policies'
  | 'graph'
  | 'cases'
  | 'reports';

export function App() {
  const [session, setSession] = useState<AuthSession | null>(() => getStoredSession());
  const [tab, setTab] = useState<TabKey>('dashboard');
  const [explorerStateFilter, setExplorerStateFilter] = useState('');

  const [adminExists, setAdminExists] = useState<boolean | null>(null);
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('Workspace Administrator');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  useEffect(() => {
    if (!session) {
      apiFetch<{ admin_exists: boolean }>('/auth/bootstrap-status')
        .then((res) => setAdminExists(res.admin_exists))
        .catch(() => setAdminExists(true));
    }
  }, [session]);

  async function doLogin(u: string, p: string) {
    setLoggingIn(true);
    setLoginError(null);
    try {
      const res = await apiFetch<AuthSession>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: u, password: p }),
      });
      saveSession(res);
      setSession(res);
      setPassword('');
    } catch (e) {
      setLoginError((e as Error).message);
    } finally {
      setLoggingIn(false);
    }
  }

  async function doBootstrapAdmin() {
    setLoggingIn(true);
    setLoginError(null);
    try {
      const res = await apiFetch<AuthSession>('/auth/bootstrap-admin', {
        method: 'POST',
        body: JSON.stringify({
          username,
          display_name: displayName,
          password,
        }),
      });
      saveSession(res);
      setSession(res);
      setAdminExists(true);
      setPassword('');
    } catch (e) {
      setLoginError((e as Error).message);
    } finally {
      setLoggingIn(false);
    }
  }

  function logout() {
    saveSession(null);
    setSession(null);
  }

  const navItems: Array<{ key: TabKey; label: string; icon: JSX.Element }> = [
    { key: 'dashboard', label: 'Executive Dashboard', icon: <LayoutDashboard size={16} /> },
    { key: 'explorer', label: 'Activity Explorer', icon: <Search size={16} /> },
    { key: 'access', label: 'Access Map', icon: <Users size={16} /> },
    { key: 'vendors', label: 'Third-Party Exposure', icon: <Building2 size={16} /> },
    { key: 'shadow-ai', label: 'Shadow AI Governance', icon: <Bot size={16} /> },
    { key: 'ownership', label: 'Data Ownership', icon: <Database size={16} /> },
    { key: 'policies', label: 'Policy Rule Library', icon: <BookOpen size={16} /> },
    { key: 'graph', label: 'Data Movement Graph', icon: <Share2 size={16} /> },
    { key: 'cases', label: 'Case Management', icon: <Briefcase size={16} /> },
    { key: 'reports', label: 'Reports & Audit Ops', icon: <FileText size={16} /> },
  ];

  return (
    <>
      <div className="lab-banner">
        LAB / FICTIONAL DATA ONLY — Project DARKMATTER Academic Data Leakage &amp; Governance Intelligence Prototype
      </div>

      {!session ? (
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: 'calc(100vh - 31px)', padding: 24 }}>
          <div className="card" style={{ width: 'min(440px, 95vw)', padding: 26 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
              <ShieldCheck size={28} color="#60a5fa" />
              <div>
                <h2 style={{ margin: 0, fontSize: 20 }}>PROJECT DARKMATTER</h2>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>Corporate Data Leakage &amp; Governance Intelligence Engine</div>
              </div>
            </div>
            <p style={{ fontSize: 13, color: '#94a3b8', marginBottom: 16 }}>
              {adminExists === false
                ? 'First-time setup: create the initial Workspace Administrator account (minimum 10-character password).'
                : 'Sign in with your assigned DARKMATTER RBAC account.'}
            </p>
            {loginError && <div className="alert-error">{loginError}</div>}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (adminExists === false) {
                  doBootstrapAdmin();
                } else {
                  doLogin(username, password);
                }
              }}
              style={{ display: 'grid', gap: 10 }}
            >
              <input
                className="input"
                placeholder="Username"
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
              {adminExists === false && (
                <input
                  className="input"
                  placeholder="Display Name"
                  required
                  minLength={2}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                />
              )}
              <input
                className="input"
                type="password"
                placeholder={adminExists === false ? 'Administrator Password (min 10 chars)' : 'Password'}
                required
                minLength={adminExists === false ? 10 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button className="btn btn-primary" type="submit" disabled={loggingIn} style={{ justifyContent: 'center' }}>
                {loggingIn
                  ? 'Working...'
                  : adminExists === false
                    ? 'Create Initial Administrator'
                    : 'Sign In'}
              </button>
            </form>
          </div>
        </div>
      ) : (
        <div className="app-shell">
          <aside className="sidebar">
            <div className="brand">
              <h1>DARKMATTER</h1>
              <p>Governance Intelligence Engine</p>
            </div>
            <nav style={{ flex: 1 }}>
              {navItems.map((item) => (
                <button
                  key={item.key}
                  className={`nav-btn ${tab === item.key ? 'active' : ''}`}
                  onClick={() => setTab(item.key)}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </button>
              ))}
            </nav>
            <div style={{ borderTop: '1px solid #334155', paddingTop: 12, fontSize: 12 }}>
              <div style={{ fontWeight: 600 }}>{session.display_name}</div>
              <div style={{ color: '#94a3b8', marginBottom: 8 }}>
                Role: <span className="badge badge-neutral">{session.role}</span>
              </div>
              <button className="btn btn-secondary btn-sm" style={{ width: '100%', justifyContent: 'center' }} onClick={logout}>
                <LogOut size={14} /> Sign Out
              </button>
            </div>
          </aside>

          <main className="main-content">
            {tab === 'dashboard' && (
              <DashboardPage
                onNavigateState={(state) => {
                  setExplorerStateFilter(state);
                  setTab('explorer');
                }}
              />
            )}
            {tab === 'explorer' && (
              <ExplorerPage
                initialStateFilter={explorerStateFilter}
                userRole={session.role}
                onOpenCasesTab={() => setTab('cases')}
              />
            )}
            {tab === 'access' && <AccessMapPage />}
            {tab === 'vendors' && <ThirdPartyPage />}
            {tab === 'shadow-ai' && <ShadowAiPage />}
            {tab === 'ownership' && <OwnershipPage />}
            {tab === 'policies' && <PoliciesPage userRole={session.role} />}
            {tab === 'graph' && <GraphPage />}
            {tab === 'cases' && <CasesPage userRole={session.role} />}
            {tab === 'reports' && <ReportsOpsPage userRole={session.role} />}
          </main>
        </div>
      )}
    </>
  );
}

export default App;
