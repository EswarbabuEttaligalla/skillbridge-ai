import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from '../context/AuthContext';

// Regression: the React Query cache was never cleared on auth transitions.
// With staleTime 30s, signing out and in as another account in the same
// SPA session showed the previous account's cached profile (stale
// "Full name" observed in production) and could leak other user-scoped
// data across accounts. Exact shared keys were audited: all use the same
// queryFn/shape, so the collision class is cross-account, fixed by
// clearing the cache on login/register/logout.
vi.mock('../api/client', () => ({
  setAccessToken: vi.fn(),
  api: vi.fn(async (path: string) => {
    if (path === '/auth/refresh') throw new Error('no session');
    if (path === '/auth/login' || path === '/auth/register') {
      return {
        access_token: 'tok',
        user: { id: 'u2', email: 'new@example.com', full_name: 'New User', role: 'student' },
      };
    }
    return {};
  }),
}));

function Harness() {
  const { user, login, logout } = useAuth();
  return (
    <div>
      <span>{user ? user.full_name : 'signed out'}</span>
      <button onClick={() => login('new@example.com', 'RiverStone42!')}>login</button>
      <button onClick={() => logout()}>logout</button>
    </div>
  );
}

describe('auth cache isolation', () => {
  it('clears previous account cache on login and logout', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 } } });
    qc.setQueryData(['my-profile'], { full_name: 'Previous Audit User' });
    qc.setQueryData(['resumes'], [{ id: 'r1' }]);
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider><Harness /></AuthProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText('signed out')).toBeTruthy();

    await user.click(screen.getByText('login'));
    expect(await screen.findByText('New User')).toBeTruthy();
    expect(qc.getQueryData(['my-profile'])).toBeUndefined();
    expect(qc.getQueryData(['resumes'])).toBeUndefined();

    qc.setQueryData(['my-profile'], { full_name: 'New User' });
    await user.click(screen.getByText('logout'));
    await waitFor(() => expect(screen.getByText('signed out')).toBeTruthy());
    expect(qc.getQueryData(['my-profile'])).toBeUndefined();
  });
});
