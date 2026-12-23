import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AnnouncementsPage } from '../pages/DashboardPage';
import { AdminPage } from '../pages/AnalyticsPages';

const deactivateAnnouncement = vi.fn(async () => ({ id: 'a1', is_active: false }));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'a1', email: 'admin@example.com', full_name: 'Platform Admin', role: 'platform_admin', is_active: true, is_email_verified: true, created_at: '2026-12-22T00:00:00Z' },
    loading: false, logout: vi.fn(),
  }),
}));
vi.mock('../api/services', () => ({
  institutionService: { list: vi.fn(async () => []), departments: vi.fn(async () => []) },
  profileService: { mine: vi.fn(), joinInstitution: vi.fn() },
  studentService: { list: vi.fn(async () => ({ items: [], total: 0 })) },
}));
vi.mock('../api/ecosystem', () => ({
  announcements: {
    list: vi.fn(async () => [1, 2, 3, 4, 5].map((n) => ({
      id: `n${n}`, title: `Announcement ${n}`, body: `Body ${n}`, audience: 'all',
      is_active: true, created_at: '2026-12-22T00:00:00Z',
    }))),
  },
  eco: {},
}));
vi.mock('../api/platform', () => ({
  downloadFile: vi.fn(),
  platform: {
    analytics: vi.fn(async () => ({})),
    adminOverview: vi.fn(async () => ({})),
    productAnalytics: vi.fn(async () => ({ funnel: [], feature_adoption_students: {}, activity_retention_proxy: {}, privacy_note: '' })),
    adminAnnouncements: vi.fn(async () => ({
      total: 2,
      items: [
        { id: 'a1', title: 'Live one', body: 'Shown', audience: 'students', is_active: true, created_at: '2026-12-22T00:00:00Z' },
        { id: 'a2', title: 'Old one', body: 'Hidden', audience: 'all', is_active: false, created_at: '2026-12-21T00:00:00Z' },
      ],
    })),
    deactivateAnnouncement: (...args: unknown[]) => deactivateAnnouncement(...(args as [])),
    createAnnouncement: vi.fn(async () => ({})),
  },
}));

const wrap = (ui: React.ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
);

describe('announcements', () => {
  it('view-all page shows every announcement, not just three', async () => {
    render(wrap(<AnnouncementsPage />));
    expect(await screen.findByText('Announcement 5')).toBeInTheDocument();
    expect(screen.getByText('Announcement 1')).toBeInTheDocument();
  });

  it('admin list shows inactive items and deactivates active ones', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true));
    render(wrap(<AdminPage />));
    await userEvent.click(await screen.findByRole('tab', { name: 'Announcements' }));
    expect(await screen.findByText('Live one')).toBeInTheDocument();
    expect(screen.getByText('Old one')).toBeInTheDocument();
    expect(screen.getByText('Deactivated')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Deactivate' }));
    await waitFor(() => expect(deactivateAnnouncement).toHaveBeenCalledWith('a1'));
  });
});
