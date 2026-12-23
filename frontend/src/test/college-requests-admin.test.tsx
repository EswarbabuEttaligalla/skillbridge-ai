import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AdminPage } from '../pages/AnalyticsPages';

const adminCollegeRequests = vi.fn(async (params: { offset?: number }) => ({
  total: 45,
  items: [{
    id: `r${params.offset ?? 0}`, name: 'Delta Institute', university: 'Delta University',
    city: 'Surat', state: 'Gujarat', country: 'India', website_url: 'https://delta.example.edu',
    institution_type: 'Engineering college', status: 'approved',
    institution_id: 'inst-123', decision_reason: null,
    reviewed_at: '2026-12-22T00:00:00Z', reviewed_by_name: 'Platform Admin',
    requested_by_name: 'Test Student', requested_by_email: 's@example.com',
    created_at: '2026-12-21T00:00:00Z',
  }],
}));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'a1', email: 'admin@example.com', full_name: 'Platform Admin', role: 'platform_admin', is_active: true, is_email_verified: true, created_at: '2026-12-22T00:00:00Z' },
    loading: false, logout: vi.fn(),
  }),
}));
vi.mock('../api/services', () => ({
  institutionService: { list: vi.fn(async () => []), departments: vi.fn(async () => []) },
}));
vi.mock('../api/platform', () => ({
  downloadFile: vi.fn(),
  platform: {
    analytics: vi.fn(async () => ({})),
    adminOverview: vi.fn(async () => ({ pending_college_requests: 0, open_reports: 0 })),
    productAnalytics: vi.fn(async () => ({ funnel: [], feature_adoption_students: {}, activity_retention_proxy: {}, privacy_note: '' })),
    adminCollegeRequests: (params: { offset?: number }) => adminCollegeRequests(params),
    decideCollegeRequest: vi.fn(async () => ({})),
  },
}));

describe('admin college requests', () => {
  it('shows detail fields and paginates beyond the first page', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter><AdminPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.click(await screen.findByRole('tab', { name: /College requests/ }));
    expect(await screen.findByText('Delta Institute')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'View details' }));
    expect(screen.getByText('Engineering college')).toBeInTheDocument();
    expect(screen.getByText('inst-123')).toBeInTheDocument();
    expect(screen.getAllByText('Platform Admin').length).toBeGreaterThan(0);
    expect(screen.getByText(/Page 1 of 3/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(adminCollegeRequests).toHaveBeenCalledWith(
      expect.objectContaining({ limit: 20, offset: 20 })));
    expect(await screen.findByText(/Page 2 of 3/)).toBeInTheDocument();
  });
});
