const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';

let accessToken: string | null = null;
export const setAccessToken = (token: string | null) => { accessToken = token; };
export const getAccessToken = () => accessToken;

export function csrfHeaders(): Record<string, string> {
  const match = document.cookie.match(/(?:^|; )skillbridge_csrf=([^;]*)/);
  return match ? { 'X-CSRF-Token': decodeURIComponent(match[1]) } : {};
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === 'string') return body.detail;
    if (body.detail && typeof body.detail.message === 'string') return body.detail.message;
    if (Array.isArray(body.detail)) return body.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ');
  } catch { /* fall through */ }
  return `Request failed (${res.status})`;
}

export async function api<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...csrfHeaders(),
      ...(options.headers ?? {}),
    },
  });
  if (res.status === 401 && retry && accessToken && !path.startsWith('/auth/')) {
    // Access token expired: try one refresh via the httpOnly cookie.
    const refreshed = await fetch(`${API_URL}/auth/refresh`, {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...csrfHeaders() }, body: '{}',
    });
    if (refreshed.ok) {
      const body = await refreshed.json();
      setAccessToken(body.access_token);
      return api<T>(path, options, false);
    }
    setAccessToken(null);
  }
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
