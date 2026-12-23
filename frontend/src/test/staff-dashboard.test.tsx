import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import DashboardPage from '../pages/DashboardPage';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 'a1', email: 'admin@example.com', full_name: '',
      role: 'platform_admin', is_active: true, is_email_verified: true,
      created_at: '2026-12-22T00:00:00Z',
    },
    loading: false, logout: vi.fn(),
  }),
}));
vi.mock('../api/services', () => ({
  profileService: { mine: vi.fn(), joinInstitution: vi.fn() },
  studentService: { list: vi.fn(async () => ({ items: [], total: 0 })) },
}));
vi.mock('../api/platform', () => ({ platform: {} }));

describe('platform admin dashboard greeting', () => {
  it('falls back to role name and platform-wide visibility wording', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter><DashboardPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Welcome, Platform Administrator\./)).toBeInTheDocument();
    expect(screen.getByText(/platform-wide visibility/)).toBeInTheDocument();
    expect(screen.queryByText(/only see students from your institution/)).not.toBeInTheDocument();
  });
});
