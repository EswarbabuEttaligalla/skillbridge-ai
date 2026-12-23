import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AdminPage } from '../pages/AnalyticsPages';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 'a1', email: 'admin@example.com', full_name: 'Platform Admin',
      role: 'platform_admin', is_active: true, is_email_verified: true,
      created_at: '2026-12-22T00:00:00Z',
    },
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
    adminOverview: vi.fn(async () => ({ users: 3, pending_college_requests: 1, open_reports: 0 })),
    productAnalytics: vi.fn(async () => ({ funnel: [], feature_adoption_students: {}, activity_retention_proxy: {}, privacy_note: '' })),
    adminCollegeRequests: vi.fn(async () => ({
      total: 1,
      items: [{
        id: 'r1', name: 'Delta Institute', city: 'Surat', state: 'Gujarat',
        status: 'pending', requested_by_name: 'Test Student',
        requested_by_email: 's@example.com', created_at: '2026-12-22T00:00:00Z',
      }],
    })),
    decideCollegeRequest: vi.fn(async () => ({})),
    adminUsers: vi.fn(async () => ({ total: 0, items: [] })),
    adminReports: vi.fn(async () => ({ total: 0, items: [] })),
    adminEvents: vi.fn(async () => ({ total: 0, items: [] })),
    adminSystem: vi.fn(async () => ({
      email_provider: 'smtp', smtp_configured: true,
      email_sent_7d: 2, email_failed_7d: 0, email_console_7d: 0,
      last_email_sent_at: null, storage_backend: 's3',
      rate_limit_backend: 'redis', celery_enabled: false,
      sandbox_mode: 'disabled', pending_college_requests: 0, open_reports: 0,
      recent_email_failures: [],
    })),
    adminConfig: vi.fn(async () => ({
      environment: 'production', database: 'postgresql',
      ai_engine: 'local-deterministic-nlp', external_ai_calls: false,
      embedding_provider: 'local-tfidf', email_provider: 'smtp',
    })),
    auditLogs: vi.fn(async () => ({ total: 0, items: [] })),
  },
}));

describe('platform administration', () => {
  it('shows college request queue with approve and reason-gated reject', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter><AdminPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Platform Administration')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /College requests/ }));
    expect(await screen.findByText('Delta Institute')).toBeInTheDocument();
    expect(screen.getAllByText(/Pending review/)[0]).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Rejection reason/), {
      target: { value: 'Website does not match' },
    });
    expect(screen.getByRole('button', { name: 'Reject' })).toBeEnabled();
  });

  it('shows human-labelled email status without credentials', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter><AdminPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.click(await screen.findByRole('tab', { name: /System & email/ }));
    expect(await screen.findByText('SMTP configured')).toBeInTheDocument();
    expect(screen.getAllByText('Email provider').length).toBeGreaterThan(0);
    expect(screen.getByText('Emails sent (7 days)')).toBeInTheDocument();
    expect(screen.getByText('Last successful delivery')).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/smtp_password|SMTP_PASSWORD/);
    // AI status: local deterministic engine only, no stale provider/model info.
    expect(await screen.findByText('AI engine')).toBeInTheDocument();
    expect(screen.getByText('local-deterministic-nlp')).toBeInTheDocument();
    expect(screen.getByText(/No — zero-cost local engine/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/openai|latency|provider configured/i);
  });
});
