import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import DashboardPage from '../pages/DashboardPage';
import type { StudentProfile, User } from '../types';

const student: User = {
  id: '1', email: 'priya@example.com', full_name: 'Priya Sharma', role: 'student',
  is_active: true, is_email_verified: true, created_at: '2026-12-21T00:00:00Z',
};

const profile: StudentProfile = {
  id: 'p1', user_id: '1', full_name: 'Priya Sharma', email: 'priya@example.com',
  phone: null, degree: 'B.Tech', specialisation: 'AI', graduation_year: 2027,
  current_academic_year: 3, current_semester: 5, bio: null,
  target_roles: ['Backend Developer'], primary_target_role: 'Backend Developer',
  secondary_target_roles: [], preferred_domains: ['Databases'], career_interests: null,
  preferred_learning_format: 'hands_on_projects', preparation_goals: null,
  target_preparation_months: 8, weekly_study_hours: 10,
  github_url: null, linkedin_url: null, portfolio_url: null, profile_photo_url: null,
  institution_id: 'i1', institution_name: 'Institute INST-A', affiliation_status: 'verified', display_name: null, headline: null, achievements: [], certifications: [], learning_interests: [], availability: null, is_public: true, visibility: {},
  department_id: 'd1', department_name: 'Computer Science',
  profile_completeness: 62, updated_at: '2026-12-21T00:00:00Z',
};

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: student, loading: false, logout: vi.fn() }),
}));
vi.mock('../api/services', () => ({
  profileService: { mine: vi.fn(async () => profile), joinInstitution: vi.fn() },
  studentService: { list: vi.fn() },
}));
vi.mock('../api/platform', () => ({
  platform: {
    skillGap: vi.fn(async () => ({
      weighted_coverage_percent: 42, priority_gaps: [{ skill: 'SQL' }],
    })),
    currentRoadmap: vi.fn(async () => null),
    resumes: vi.fn(async () => []),
    interviews: vi.fn(async () => ({ interviews: [], trend: [] })),
    attempts: vi.fn(async () => []),
  },
}));

describe('student dashboard', () => {
  it('renders only real profile and readiness data', async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter><DashboardPage /></MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Hello, Priya')).toBeInTheDocument();
    expect(screen.getByText('62%')).toBeInTheDocument();
    expect(screen.getByText('Backend Developer')).toBeInTheDocument();
    expect(await screen.findByText('42%')).toBeInTheDocument();
    // No fabricated readiness or placement numbers.
    expect(screen.queryByText(/placement probability/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/readiness score/i)).not.toBeInTheDocument();
    // Onboarding journey: profile 62% + no resume => next action is profile.
    expect(await screen.findByText('Your career journey')).toBeInTheDocument();
    expect(screen.getAllByText(/Gap = max\(0, Required − Verified\)/).length).toBeGreaterThan(0);
    expect(screen.getByRole('progressbar', { name: 'Journey progress' })).toBeInTheDocument();
  });
});
