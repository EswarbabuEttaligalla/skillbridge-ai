import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { InstitutionsPage } from '../pages/StaffPages';
import { AdminPage } from '../pages/AnalyticsPages';

const assignStaff = vi.fn(async () => ({}));
const updateDepartment = vi.fn(async () => ({}));
const updateCareerRequirement = vi.fn(async () => ({}));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 's1', email: 'staff@example.com', full_name: 'College Admin', role: 'college_admin', is_active: true, is_email_verified: true, created_at: '2026-12-22T00:00:00Z' },
    loading: false, logout: vi.fn(),
  }),
}));
vi.mock('../api/ecosystem', () => ({ eco: {} }));
vi.mock('../api/services', () => ({
  institutionService: {
    list: vi.fn(async () => [{ id: 'inst1', name: 'Institute INST-A', code: 'INST-A', city: null, state: null, is_active: true, join_code: 'SB-TEST' }]),
    departments: vi.fn(async () => [{ id: 'd1', institution_id: 'inst1', name: 'Computer Science', code: 'CSE' }]),
    staff: vi.fn(async () => []),
    assignStaff: (...a: unknown[]) => assignStaff(...(a as [])),
    updateDepartment: (...a: unknown[]) => updateDepartment(...(a as [])),
  },
  profileService: {}, studentService: {},
}));
vi.mock('../api/platform', () => ({
  downloadFile: vi.fn(),
  platform: {
    analytics: vi.fn(async () => ({})),
    adminOverview: vi.fn(async () => ({})),
    productAnalytics: vi.fn(async () => ({ funnel: [], feature_adoption_students: {}, activity_retention_proxy: {}, privacy_note: '' })),
    careers: vi.fn(async () => [{
      id: 'c1', name: 'Backend Developer', description: '', fundamentals: [],
      requirements: [{ skill: 'Python', required_proficiency: 7, is_preferred: false, weight: 1 }],
    }]),
    taxonomy: vi.fn(async () => [{ category: 'Languages', skills: [{ name: 'Python' }, { name: 'Go' }] }]),
    updateCareerRequirement: (...a: unknown[]) => updateCareerRequirement(...(a as [])),
  },
}));

const wrap = (ui: React.ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
);

describe('staff assign + department edit', () => {
  it('assigns an existing account and edits a department', async () => {
    render(wrap(<InstitutionsPage />));
    expect(await screen.findByText(/Assign an existing account as staff/)).toBeInTheDocument();
    // College admins cannot assign a peer college admin.
    expect(screen.queryByRole('option', { name: 'College Administrator' })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Existing account email'), 'officer@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Assign existing account' }));
    await waitFor(() => expect(assignStaff).toHaveBeenCalledWith('inst1', {
      email: 'officer@example.com', role: 'placement_officer', department_id: undefined,
    }));
    await userEvent.click(screen.getByRole('button', { name: 'Edit department Computer Science' }));
    const code = screen.getByLabelText('Edit department code');
    await userEvent.clear(code);
    await userEvent.type(code, 'CS');
    await userEvent.click(screen.getByRole('button', { name: 'Save department' }));
    await waitFor(() => expect(updateDepartment).toHaveBeenCalledWith(
      'inst1', 'd1', { name: 'Computer Science', code: 'CS' }));
  });

  it('platform admin edits a career requirement', async () => {
    render(wrap(<AdminPage />));
    await userEvent.click(await screen.findByRole('tab', { name: 'Career requirements' }));
    const input = await screen.findByLabelText('Required proficiency for Python');
    await userEvent.clear(input);
    await userEvent.type(input, '8');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(updateCareerRequirement).toHaveBeenCalledWith(
      'Backend Developer',
      { skill: 'Python', required_proficiency: 8, is_preferred: false, weight: 1 }));
  });
});
