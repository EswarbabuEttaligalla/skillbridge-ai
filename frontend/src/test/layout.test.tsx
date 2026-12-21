import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import Layout from '../components/Layout';
import type { User } from '../types';

const student: User = {
  id: '1', email: 'priya@example.com', full_name: 'Priya Sharma', role: 'student',
  is_active: true, is_email_verified: true, created_at: '2026-12-21T00:00:00Z',
};

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: student, loading: false, logout: vi.fn() }),
}));

describe('application layout', () => {
  it('shows full student navigation and a mobile menu', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<p>Dashboard content</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText('Dashboard content')).toBeInTheDocument();
    expect(screen.getAllByText('Resume Intelligence').length).toBeGreaterThan(0);
    expect(screen.getAllByText('AI Career Assistant').length).toBeGreaterThan(0);
    expect(screen.queryByText('Skill Analytics')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Open menu' }));
    expect(screen.getByRole('button', { name: 'Close menu' })).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: /My Profile/ }).length).toBeGreaterThan(0);
  });
});
