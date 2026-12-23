import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { BookmarksPage, ConnectionsPage, PostDetailPage, StudyGroupDetailPage } from '../pages/EcosystemPages';

const unblock = vi.fn(async () => ({ blocked: false }));
const removePost = vi.fn(async () => ({ removed: true }));
const removeComment = vi.fn(async () => ({ removed: true }));
const acceptInvite = vi.fn(async () => ({}));
const invite = vi.fn(async () => ({ invited: true }));
const author = { user_id: 'me', name: 'Me', is_self: true };
const post = {
  id: 'p1', community_id: 'c1', kind: 'post', title: 'Saved post', body: 'Body',
  tags: [], author, upvotes: 1, comment_count: 1, has_upvoted: false,
  is_bookmarked: true, created_at: '2026-12-22T00:00:00Z',
  comments: [{ id: 'cm1', parent_id: null, body: 'My comment', is_answer: false, author, created_at: '2026-12-22T00:00:00Z' }],
};
vi.mock('../api/services', () => ({ profileService: { mine: vi.fn(async () => ({})) } }));
vi.mock('../api/ecosystem', () => ({
  eco: {},
  discover: {},
  collab: {},
  events: {},
  messaging: {},
  accountability: {},
  network: {
    connections: vi.fn(async () => [
      { connection_id: 'cn1', status: 'accepted', student: {
        user_id: 'u9', name: 'Invitee Nine', headline: null, photo_url: null, college: null,
        college_id: null, affiliation_status: null, city: null, state: null, degree: null,
        department: null, graduation_year: null, bio: null, target_roles: [],
        career_interests: null, learning_interests: [], availability: null, achievements: [],
        certifications: [], github_url: null, linkedin_url: null, portfolio_url: null,
        skills: [], verified_skills: [], projects: [], profile_completeness: 10,
        connection_status: 'accepted', connection_id: 'cn1', connection_direction: null,
        is_following: false, is_self: false,
      } },
    ]),
    blocks: vi.fn(async () => [{ user_id: 'u2', name: 'Blocked Two', blocked_at: '2026-12-20T00:00:00Z' }]),
    unblock: (...a: unknown[]) => unblock(...(a as [])),
    report: vi.fn(async () => ({})),
  },
  communities: {
    bookmarks: vi.fn(async () => [post]),
    post: vi.fn(async () => post),
    get: vi.fn(async () => ({ id: 'c1', my_role: 'member' })),
    bookmark: vi.fn(async () => ({ is_bookmarked: false })),
    upvote: vi.fn(async () => ({ has_upvoted: true })),
    removePost: (...a: unknown[]) => removePost(...(a as [])),
    removeComment: (...a: unknown[]) => removeComment(...(a as [])),
    comment: vi.fn(async () => ({})),
  },
  studyGroups: {
    get: vi.fn(async (id: string) => {
      if (id === 'private1') throw new Error('Study group not found');
      return {
        id, name: 'DSA Group', topic: 'DSA', description: '', goal: '', weekly_target: '',
        resources: [], is_public: true, owner: null, member_count: 1, is_member: true,
        is_owner: true, members: [], checkins: [], sessions: [], total_minutes: 0,
      };
    }),
    invite: (...a: unknown[]) => invite(...(a as [])),
    acceptInvite: (...a: unknown[]) => acceptInvite(...(a as [])),
    join: vi.fn(async () => ({})),
    checkin: vi.fn(async () => ({})),
    session: vi.fn(async () => ({})),
  },
}));

const wrap = (ui: React.ReactNode, path = '/') => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/" element={ui} />
        <Route path="/posts/:postId" element={ui} />
        <Route path="/study-groups/:groupId" element={ui} />
        <Route path="/communities/:communityId" element={<p>Community page</p>} />
      </Routes>
    </MemoryRouter>
  </QueryClientProvider>
);

describe('ecosystem wiring', () => {
  it('blocked tab lists blocked students and unblocks', async () => {
    render(wrap(<ConnectionsPage />));
    await userEvent.click(screen.getByRole('button', { name: 'Blocked' }));
    expect(await screen.findByText('Blocked Two')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Unblock' }));
    await waitFor(() => expect(unblock).toHaveBeenCalledWith('u2'));
    expect(await screen.findByText(/unblocked/)).toBeInTheDocument();
  });

  it('saved posts page lists bookmarks', async () => {
    render(wrap(<BookmarksPage />));
    expect(await screen.findByText('Saved post')).toBeInTheDocument();
  });

  it('author can delete own comment and remove own post', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true));
    render(wrap(<PostDetailPage />, '/posts/p1'));
    expect(await screen.findByText('My comment')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Delete comment' }));
    await waitFor(() => expect(removeComment).toHaveBeenCalledWith('cm1'));
    await userEvent.click(screen.getByRole('button', { name: 'Remove post' }));
    await waitFor(() => expect(removePost).toHaveBeenCalledWith('p1'));
    expect(await screen.findByText('Community page')).toBeInTheDocument();
  });

  it('member can invite a connection; invitee can accept a private-group invite', async () => {
    const { unmount } = render(wrap(<StudyGroupDetailPage />, '/study-groups/g1'));
    expect(await screen.findByText('DSA Group')).toBeInTheDocument();
    expect(await screen.findByRole('option', { name: 'Invitee Nine' })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Invite a connection'), 'u9');
    await userEvent.click(screen.getByRole('button', { name: 'Send invitation' }));
    await waitFor(() => expect(invite).toHaveBeenCalledWith('g1', 'u9'));
    unmount();
    render(wrap(<StudyGroupDetailPage />, '/study-groups/private1'));
    await userEvent.click(await screen.findByRole('button', { name: 'Accept invitation' }));
    await waitFor(() => expect(acceptInvite).toHaveBeenCalledWith('private1'));
  });
});
