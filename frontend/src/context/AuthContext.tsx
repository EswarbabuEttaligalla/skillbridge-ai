import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, setAccessToken } from '../api/client';
import type { TokenResponse, User } from '../types';

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (input: { email: string; password: string; full_name: string; institution_code?: string; institution_id?: string }) => Promise<TokenResponse>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Restore session from the httpOnly refresh cookie, if present.
    api<TokenResponse>('/auth/refresh', { method: 'POST', body: '{}' }, false)
      .then((body) => { setAccessToken(body.access_token); setUser(body.user); })
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const body = await api<TokenResponse>('/auth/login', {
      method: 'POST', body: JSON.stringify({ email, password }),
    }, false);
    setAccessToken(body.access_token);
    setUser(body.user);
    return body.user;
  }, []);

  const register = useCallback(async (input: { email: string; password: string; full_name: string; institution_code?: string; institution_id?: string }) => {
    const body = await api<TokenResponse>('/auth/register', {
      method: 'POST', body: JSON.stringify(input),
    }, false);
    setAccessToken(body.access_token);
    setUser(body.user);
    return body;
  }, []);

  const logout = useCallback(async () => {
    try { await api('/auth/logout', { method: 'POST', body: '{}' }, false); } catch { /* already signed out */ }
    setAccessToken(null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
