import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AffiliationsPage } from '../pages/StaffPages';

const decideAffiliation = vi.fn(async () => ({ membership_id: 'm1', affiliation_status: 'verified' }));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { id: 's1', role: 'college_admin', full_name: 'Staff' }, loading: false, logout: vi.fn() }),
}));
vi.mock('../api/services', () => ({
  institutionService: {
    list: vi.fn(async () => [{ id: 'inst1', name: 'Institute INST-A', code: 'INST-A', city: null, state: null, is_active: true, join_code: null }]),
    departments: vi.fn(async () => []), staff: vi.fn(async () => []),
  },
  profileService: {}, studentService: {},
}));
vi.mock('../api/ecosystem', () => ({
  eco: {
    affiliationRequests: vi.fn(async () => [
      { membership_id: 'm2', user_id: 'u2', full_name: 'Selected Student', email: 'sel@example.com', affiliation_status: 'selected' },
      { membership_id: 'm1', user_id: 'u1', full_name: 'Pending Student', email: 'pen@example.com', affiliation_status: 'pending' },
    ]),
    decideAffiliation: (...args: unknown[]) => decideAffiliation(...(args as [])),
  },
}));

describe('affiliation verification queue', () => {
  it('lists pending first, requires rejection reason, approves via API', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter><AffiliationsPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Pending Student')).toBeInTheDocument();
    expect(screen.getByText('Verification requested')).toBeInTheDocument();
    expect(screen.getByText('Selected, unverified')).toBeInTheDocument();
    const rejectButtons = screen.getAllByRole('button', { name: 'Reject' });
    expect(rejectButtons[0]).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Rejection reason for Pending Student'), 'No record found');
    expect(rejectButtons[0]).toBeEnabled();
    await userEvent.click(screen.getAllByRole('button', { name: 'Approve affiliation' })[0]);
    await waitFor(() => expect(decideAffiliation).toHaveBeenCalledWith('inst1', 'm1', true, 'No record found'));
    expect(await screen.findByText(/Affiliation verified/)).toBeInTheDocument();
  });
});
