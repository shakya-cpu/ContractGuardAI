import { FormEvent, useEffect, useState } from 'react';
import { NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { checkBackend } from './api/health';
import { AuthUser, currentUser, login, logout } from './api/auth';
import CompanyPlaybook from './features/playbooks/CompanyPlaybook';
import ContractWorkspace from './features/contracts/ContractWorkspace';
import ReviewHistory from './features/contracts/ReviewHistory';
import Dashboard from './features/dashboard/Dashboard';

const navigation = [
  { label: 'Dashboard', path: '/', icon: '▦' },
  { label: 'Company Playbook', path: '/policies', icon: '▤' },
  { label: 'Contract Review', path: '/contracts', icon: '⌕' },
  { label: 'Review History', path: '/history', icon: '◷' },
];

function getSavedTheme(): 'light' | 'dark' {
  try { return typeof localStorage !== 'undefined' && localStorage.getItem('contractguard_theme') === 'dark' ? 'dark' : 'light'; }
  catch { return 'light'; }
}

function LoginScreen({ onSignedIn }: { onSignedIn: (user: AuthUser) => void }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState('');

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      setStage('Checking your credentials…');
      await login(email, password);
      setStage('Loading your account…');
      const user = await currentUser();
      if (!user) throw new Error('Your session could not be started. Please sign in again.');
      onSignedIn(user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Sign-in failed. Please try again.');
    } finally {
      setBusy(false);
      setStage('');
    }
  }

  return <main className="auth-screen"><div className="auth-card"><div className="brand auth-brand"><div className="brand-mark">C</div><div><strong>ContractGuard</strong><small>LEGAL WORKSPACE</small></div></div><p className="eyebrow">SECURE SIGN IN</p><h1>Welcome back</h1><p className="lede">Sign in to continue to your contract review workspace.</p><form className="auth-form" onSubmit={handleSubmit}><label htmlFor="email">Work email</label><input id="email" type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} /><label htmlFor="password">Password</label><input id="password" type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />{error && <p className="form-error" role="alert">{error}</p>}<button className="primary-button auth-submit" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <span>→</span></button>{busy && <p className="auth-progress" role="status">{stage}</p>}</form><p className="auth-note">AI recommendations are advisory and require human review.</p></div></main>;
}

function Workspace({ user, onLogout, backendOnline, theme, onToggleTheme }: { user: AuthUser; onLogout: () => void; backendOnline: boolean | null; theme: 'light' | 'dark'; onToggleTheme: () => void }) {
  const location = useLocation();
  const currentPage = navigation.find((item) => item.path === location.pathname)?.label ?? 'Workspace';
  return <div className="app-shell"><aside className="sidebar"><div className="brand"><div className="brand-mark">C</div><div><strong>ContractGuard</strong><small>LEGAL WORKSPACE</small></div></div><div className="workspace-label">WORKSPACE</div><nav aria-label="Main navigation">{navigation.map((item) => <NavLink key={item.path} to={item.path} end={item.path === '/'} className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}><span className="nav-icon">{item.icon}</span>{item.label}</NavLink>)}</nav><div className="sidebar-bottom"><div className="disclaimer"><span>✳</span><p>AI recommendations are advisory and require human review.</p></div><div className="user-card"><div className="avatar">{user.email.slice(0, 1).toUpperCase()}</div><div className="user-copy"><strong>{user.email}</strong><span>{user.role === 'ADMIN' ? 'Administrator' : 'Reviewer'}</span></div><button aria-label="Sign out" className="signout-button" onClick={onLogout}>↪</button></div></div></aside><main className="main-area"><header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <strong>{currentPage}</strong></div><div className="topbar-tools"><div className="topbar-status"><span className={`status-dot ${backendOnline ? 'online' : backendOnline === false ? 'offline' : ''}`} />{backendOnline ? 'Backend connected' : backendOnline === false ? 'Backend unavailable' : 'Checking backend'}</div><button className="theme-toggle" type="button" onClick={onToggleTheme} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`} title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}><span aria-hidden="true">{theme === 'light' ? '☾' : '☀'}</span><span>{theme === 'light' ? 'Dark' : 'Light'}</span></button></div></header><div className="page-content"><Routes><Route path="/" element={<Dashboard />} /><Route path="/policies" element={<CompanyPlaybook user={user} />} /><Route path="/contracts" element={<ContractWorkspace />} /><Route path="/history" element={<ReviewHistory isAdmin={user.role === 'ADMIN'} />} /></Routes></div><footer>ContractGuard AI <span>•</span> Secure contract decision support</footer></main></div>;
}

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [theme, setTheme] = useState<'light' | 'dark'>(getSavedTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { if (typeof localStorage !== 'undefined') localStorage.setItem('contractguard_theme', theme); } catch { /* Theme still works for the current session. */ }
  }, [theme]);

  useEffect(() => {
    currentUser().then(setUser).catch(() => setUser(null)).finally(() => setAuthLoading(false));
    checkBackend().then(setBackendOnline);
  }, []);

  async function signOut() {
    try {
      await logout();
    } finally {
      setUser(null);
    }
  }

  if (authLoading) return <main className="auth-screen"><p>Loading secure workspace…</p></main>;
  if (!user) return <LoginScreen onSignedIn={setUser} />;
  return <Workspace user={user} onLogout={() => { void signOut(); }} backendOnline={backendOnline} theme={theme} onToggleTheme={() => setTheme((current) => current === 'light' ? 'dark' : 'light')} />;
}
