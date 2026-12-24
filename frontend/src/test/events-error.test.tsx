import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { CollabProjectsPage, EventsPage } from '../pages/EcosystemPages';

const listEvents = vi.fn();
const listCollab = vi.fn();
vi.mock('../api/services', () => ({ profileService: { mine: vi.fn(async () => ({})) } }));
vi.mock('../api/ecosystem', () => ({
  eco: {},
  discover: {},
  network: {},
  communities: {},
  studyGroups: {},
  messaging: {},
  accountability: {},
  collab: { list: (...a: unknown[]) => listCollab(...a), create: vi.fn() },
  events: {
    list: (...a: unknown[]) => listEvents(...a),
    create: vi.fn(), register: vi.fn(), cancel: vi.fn(), save: vi.fn(),
  },
}));

const wrap = (ui: React.ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
);

describe('events/collab error states (Phase 3 QA)', () => {
  it('events load failure shows an error with retry, not the empty state', async () => {
    listEvents.mockRejectedValueOnce(new Error('502 Bad Gateway'));
    listEvents.mockResolvedValue([]);
    render(wrap(<EventsPage />));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Could not load events/);
    expect(screen.queryByText(/No upcoming events listed yet/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText(/No upcoming events listed yet/)).toBeInTheDocument();
  });

  it('collab load failure shows an error, not the empty state', async () => {
    listCollab.mockRejectedValue(new Error('Network down'));
    render(wrap(<CollabProjectsPage />));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Could not load projects/);
    expect(screen.queryByText(/No projects found/)).not.toBeInTheDocument();
  });
});
