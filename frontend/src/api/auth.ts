const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api/v1';
const AUTH_REQUEST_TIMEOUT_MS = 20_000;

function authRequestOptions(init: RequestInit = {}): RequestInit {
  return { ...init, signal: AbortSignal.timeout(AUTH_REQUEST_TIMEOUT_MS) };
}

function connectionError(reason: unknown): Error {
  if (reason instanceof DOMException && reason.name === 'TimeoutError') {
    return new Error('Sign-in took too long. Check that the backend and database are running, then try again.');
  }
  if (reason instanceof TypeError) return new Error('Could not connect to the authentication service. Check that the backend is running.');
  return reason instanceof Error ? reason : new Error('Sign-in failed. Please try again.');
}

export type AuthUser = {
  id: number;
  email: string;
  role: 'ADMIN' | 'REVIEWER';
  is_active: boolean;
  created_at: string;
};

export async function login(email: string, password: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}/auth/login`, authRequestOptions({
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }));
  } catch (reason) {
    throw connectionError(reason);
  }
  if (!response.ok) throw new Error(await errorMessage(response));
  const data: { access_token: string } = await response.json();
  sessionStorage.setItem('contractguard_access_token', data.access_token);
}

export async function currentUser(): Promise<AuthUser | null> {
  const token = sessionStorage.getItem('contractguard_access_token');
  if (!token) return null;
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}/auth/me`, authRequestOptions({ headers: { Authorization: `Bearer ${token}` } }));
  } catch (reason) {
    sessionStorage.removeItem('contractguard_access_token');
    throw connectionError(reason);
  }
  if (!response.ok) {
    sessionStorage.removeItem('contractguard_access_token');
    return null;
  }
  return response.json();
}

export async function logout(): Promise<void> {
  const token = sessionStorage.getItem('contractguard_access_token');
  if (token) {
    try {
      await fetch(`${apiBaseUrl}/auth/logout`, { method: 'POST', headers: { Authorization: `Bearer ${token}` } });
    } finally {
      sessionStorage.removeItem('contractguard_access_token');
    }
  } else {
    sessionStorage.removeItem('contractguard_access_token');
  }
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return body.error?.message ?? 'Sign-in failed. Check your credentials and try again.';
  } catch {
    return 'Could not connect to the authentication service.';
  }
}
