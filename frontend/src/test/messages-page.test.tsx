import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import AssistantPage from '../pages/AssistantPage';
import { MessagesPage } from '../pages/EcosystemPages';

// Regression: Assistant and Messages both used queryKey ['conversations']
// with different payload shapes (array vs {items}). Visiting Assistant first
// poisoned the cache and Messages crashed on data.items.length.
const conversations = vi.fn(async () => ({ unread: 0, items: [] }));

vi.mock('../api/platform', () => ({
  platform: {
    mentor: vi.fn(async () => ({
      target_role: 'Backend Developer', verified_facts: {}, weekly_plan: [],
      project_recommendations: [],
    })),
    mentorAsk: vi.fn(),
    conversations: vi.fn(async () => [{ id: 'a1', title: 'Career conversation' }]),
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
    messaging: {
      conversations: (...a: unknown[]) => conversations(...(a as [])),
      history: vi.fn(async () => ({ student: null, messages: [], total: 0, has_more: false })),
      send: vi.fn(),
    },
  };
});

function renderWithClient(ui: React.ReactNode, client?: QueryClient) {
  const qc = client ?? new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 30_000 } },
  });
  return { qc, ...render(
    <QueryClientProvider client={qc}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>,
  ) };
}

describe('MessagesPage', () => {
  it('does not crash after Assistant page populated its conversations cache', async () => {
    const { qc, unmount } = renderWithClient(<AssistantPage />);
    expect(await screen.findByText(/Career mentor/)).toBeTruthy();
    unmount();
    renderWithClient(<MessagesPage />, qc);
    expect(await screen.findByText('No conversations yet')).toBeTruthy();
  });

  it('renders populated conversations', async () => {
    conversations.mockResolvedValueOnce({
      unread: 1,
      items: [{
        conversation_id: 'c9', unread: 1, last_message: 'Hello there',
        student: { user_id: 'u2', name: 'Devika', college: 'ABC College' },
      }],
    } as never);
    renderWithClient(<MessagesPage />);
    expect(await screen.findByText(/Devika/)).toBeTruthy();
    expect(screen.getByText('Hello there')).toBeTruthy();
  });

  it('shows an error state when the API fails', async () => {
    conversations.mockRejectedValueOnce(new Error('Request failed (502)'));
    renderWithClient(<MessagesPage />);
    expect(await screen.findByText(/Could not load conversations/)).toBeTruthy();
  });
});
