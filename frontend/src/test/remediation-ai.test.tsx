import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import AssistantPage from '../pages/AssistantPage';
import { CommunitiesPage } from '../pages/EcosystemPages';

const mentorAsk = vi.fn(async () => ({
  answer: 'Your top verified-evidence gap is SQL.',
  engine: 'local-deterministic-nlp',
  citations: [{ index: 1, title: 'Your skill evidence', personal: true }],
  note: 'Verified facts come from assessments.',
}));

vi.mock('../api/platform', () => ({
  platform: {
    mentor: vi.fn(async () => ({
      target_role: 'Backend Developer',
      verified_facts: { coverage_percent: 40 },
      weekly_plan: [{ day: 'Mon-Tue', hours: 2, action: 'Study SQL' }],
      project_recommendations: [],
    })),
    mentorAsk: (...args: unknown[]) => mentorAsk(...(args as [])),
    conversations: vi.fn(async () => []),
    conversation: vi.fn(async () => null),
    createConversation: vi.fn(async () => ({ id: 'c1' })),
    deleteConversation: vi.fn(),
    chat: vi.fn(),
  },
}));

vi.mock('../api/ecosystem', async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>();
  return {
    ...actual,
    communities: {
      list: vi.fn(async () => []),
      intelligence: vi.fn(async () => ({
        placement_preparation_indicator: { score_percent: 35 },
        unanswered_questions: [],
        relevant_communities: [],
        upcoming_events: [],
        knowledgeable_answerers: [{
          user_id: 'u2', name: 'Devika',
          reason: 'Assessment-verified in SQL, needed by unanswered questions.',
        }],
        project_opportunities: [{
          id: 'p9', title: 'Study Buddy API', reason: 'Matches your gaps.',
          you_can_contribute: ['Python'], gap_skills: ['SQL'],
        }],
      })),
      create: vi.fn(), join: vi.fn(), leave: vi.fn(), suggestTags: vi.fn(),
    },
  };
});

function renderWithClient(ui: React.ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('remediation frontend integration', () => {
  it('mentor Q&A calls the real mentorAsk client and renders answer + citations', async () => {
    renderWithClient(<AssistantPage />);
    const input = await screen.findByLabelText('Ask your career mentor');
    fireEvent.change(input, { target: { value: 'What are my gaps?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask mentor' }));
    expect(await screen.findByText(/top verified-evidence gap is SQL/)).toBeInTheDocument();
    expect(screen.getByText(/Your skill evidence/)).toBeInTheDocument();
    expect(mentorAsk).toHaveBeenCalledWith('What are my gaps?', []);
  });

  it('community intelligence renders knowledgeable answerers and project opportunities', async () => {
    renderWithClient(<CommunitiesPage />);
    expect(await screen.findByText('Devika')).toBeInTheDocument();
    expect(screen.getByText(/Assessment-verified in SQL/)).toBeInTheDocument();
    expect(screen.getByText('Study Buddy API')).toBeInTheDocument();
    expect(screen.getByText(/You can contribute: Python/)).toBeInTheDocument();
  });
});
