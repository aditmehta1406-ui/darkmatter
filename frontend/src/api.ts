export interface AuthSession {
  access_token: string;
  username: string;
  display_name: string;
  role: 'admin' | 'reviewer' | 'analyst' | 'read_only';
}

export const ROLE_DESCRIPTIONS: Record<AuthSession['role'], string> = {
  admin: 'Full platform access, user management, policies, roles & configuration',
  reviewer: 'Investigation reviews, approvals, vendor reviews & remediation',
  analyst: 'Activity Explorer, evidence review & investigation handling',
  read_only: 'Dashboards, reports & permitted read-only records',
};

const API_BASE = '/api';

export function getStoredSession(): AuthSession | null {
  const raw = localStorage.getItem('darkmatter_session');
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<AuthSession>;
    if (!parsed || typeof parsed.access_token !== 'string' || typeof parsed.username !== 'string' || typeof parsed.role !== 'string') {
      localStorage.removeItem('darkmatter_session');
      return null;
    }
    return parsed as AuthSession;
  } catch {
    localStorage.removeItem('darkmatter_session');
    return null;
  }
}

export function saveSession(session: AuthSession | null) {
  if (!session) {
    localStorage.removeItem('darkmatter_session');
  } else {
    localStorage.setItem('darkmatter_session', JSON.stringify(session));
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = getStoredSession();
  const headers = new Headers(init.headers || {});
  if (session?.access_token) {
    headers.set('Authorization', `Bearer ${session.access_token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && !path.includes('/auth/login')) {
    saveSession(null);
    window.dispatchEvent(new CustomEvent('darkmatter:unauthorized'));
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function apiDownload(path: string, filenameFallback: string) {
  const session = getStoredSession();
  const headers = new Headers();
  if (session?.access_token) {
    headers.set('Authorization', `Bearer ${session.access_token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (res.status === 401) {
    saveSession(null);
    window.dispatchEvent(new CustomEvent('darkmatter:unauthorized'));
    throw new Error('Session expired. Please sign in again.');
  }
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filenameFallback;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
