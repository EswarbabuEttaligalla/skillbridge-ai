import { api } from './client';

export interface College {
  id: string; name: string; code: string; university: string | null;
  city: string | null; state: string | null; country: string | null;
  institution_type: string | null; website_url: string | null;
  logo_url: string | null; description: string | null; student_count: number;
}

export interface CollegeRequest {
  id: string; name: string; university: string | null; city: string | null;
  state: string | null; country: string | null; website_url: string | null;
  institution_type: string | null;
  status: string; institution_id: string | null; created_at: string;
  decision_reason: string | null; reviewed_at: string | null;
  reviewed_by_name: string | null;
  requested_by_name: string | null; requested_by_email: string | null;
}

const qs = (params: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
};

export interface AffiliationRequest {
  membership_id: string; user_id: string; full_name: string;
  email: string; affiliation_status: string;
}

export const eco = {
  colleges: (q = '') => api<College[]>(`/colleges${qs({ q, limit: 20 })}`),
  college: (id: string) => api<College>(`/colleges/${id}`),
  selectCollege: (id: string) =>
    api<unknown>(`/colleges/${id}/select`, { method: 'POST', body: '{}' }),
  requestVerification: () =>
    api<unknown>('/colleges/me/request-verification', { method: 'POST', body: '{}' }),
  requestCollege: (body: Record<string, string>) =>
    api<CollegeRequest>('/college-requests', { method: 'POST', body: JSON.stringify(body) }),
  myCollegeRequests: () => api<CollegeRequest[]>('/college-requests/mine'),
  affiliationRequests: (collegeId: string) =>
    api<AffiliationRequest[]>(`/colleges/${collegeId}/affiliation-requests`),
  decideAffiliation: (collegeId: string, membershipId: string, approve: boolean, reason?: string) =>
    api<{ membership_id: string; affiliation_status: string }>(
      `/colleges/${collegeId}/affiliation-requests/${membershipId}/decide`,
      { method: 'POST', body: JSON.stringify({ approve, reason: reason || undefined }) }),
};

export interface PublicStudent {
  user_id: string; name: string; headline: string | null; photo_url: string | null;
  college: string | null; college_id: string | null; affiliation_status: string | null;
  city: string | null; state: string | null; degree: string | null;
  department: string | null; graduation_year: number | null; bio: string | null;
  target_roles: string[]; career_interests: string | null; learning_interests: string[];
  availability: string | null; achievements: string[]; certifications: string[];
  github_url: string | null; linkedin_url: string | null; portfolio_url: string | null;
  skills: { name: string; evidence: string }[]; verified_skills: string[];
  projects: { title: string; status: string; github_url: string | null }[];
  profile_completeness: number; connection_status: string | null;
  connection_id: string | null; connection_direction: string | null;
  is_following: boolean; is_self: boolean; shared?: string[];
}

export const discover = {
  students: (params: Record<string, string | number | undefined>) =>
    api<{ items: PublicStudent[]; total: number }>(`/discover/students${qs(params)}`),
  recommended: () => api<PublicStudent[]>('/discover/recommended'),
  teammates: (needed = '') =>
    api<Record<string, any>>(`/discover/teammates${needed ? `?needed=${encodeURIComponent(needed)}` : ''}`),
  publicProfile: (id: string) => api<PublicStudent>(`/students/${id}/public-profile`),
};

export interface ConnectionItem { connection_id: string; status: string; student: PublicStudent }
export interface AppNotification {
  id: string; kind: string; title: string; body: string;
  link: string | null; is_read: boolean; created_at: string;
}

export const network = {
  connect: (id: string) => api(`/connections/${id}`, { method: 'POST', body: '{}' }),
  respond: (id: string, approve: boolean) =>
    api(`/connections/${id}/respond`, { method: 'POST', body: JSON.stringify({ approve }) }),
  removeConnection: (id: string) => api(`/connections/${id}`, { method: 'DELETE' }),
  connections: (box: string) => api<ConnectionItem[]>(`/connections?box=${box}`),
  follow: (id: string) => api(`/follows/${id}`, { method: 'POST', body: '{}' }),
  unfollow: (id: string) => api(`/follows/${id}`, { method: 'DELETE' }),
  block: (id: string) => api(`/blocks/${id}`, { method: 'POST', body: '{}' }),
  blocks: () => api<Array<{ user_id: string; name: string; blocked_at: string }>>('/blocks'),
  unblock: (id: string) => api(`/blocks/${id}`, { method: 'DELETE' }),
  report: (targetType: string, targetId: string, reason: string) =>
    api('/reports', { method: 'POST', body: JSON.stringify({ target_type: targetType, target_id: targetId, reason }) }),
  notifications: () => api<{ unread: number; items: AppNotification[] }>('/notifications'),
  readAll: () => api('/notifications/read-all', { method: 'POST', body: '{}' }),
  readOne: (id: string) => api(`/notifications/${id}/read`, { method: 'POST', body: '{}' }),
  prefs: () => api<{ muted_kinds: string[] }>('/notifications/preferences'),
  setPrefs: (muted: string[]) =>
    api('/notifications/preferences', { method: 'PUT', body: JSON.stringify({ muted_kinds: muted }) }),
};

export interface CollabProject {
  id: string; title: string; description: string; technologies: string[];
  required_skills: string[]; roles_needed: string[]; positions: number;
  difficulty: string; duration_weeks: number | null;
  application_deadline: string | null; github_url: string | null; status: string;
  owner: PublicStudent | null; member_count: number; is_owner: boolean; is_member: boolean;
  members?: { user_id: string; role: string; student: PublicStudent | null }[];
  tasks?: { id: string; title: string; status: string; assignee_id: string | null }[];
  updates?: { id: string; author_name: string; body: string; created_at: string }[];
  my_application?: { id: string; status: string; role: string } | null;
}

export const collab = {
  list: (params: Record<string, string | undefined>) =>
    api<CollabProject[]>(`/collab-projects${qs(params)}`),
  get: (id: string) => api<CollabProject>(`/collab-projects/${id}`),
  teamRecommendations: (id: string) =>
    api<Record<string, any>>(`/collab-projects/${id}/team-recommendations`),
  create: (body: Record<string, unknown>) =>
    api<CollabProject>('/collab-projects', { method: 'POST', body: JSON.stringify(body) }),
  patch: (id: string, body: Record<string, unknown>) =>
    api<CollabProject>(`/collab-projects/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  apply: (id: string, role: string, message: string) =>
    api(`/collab-projects/${id}/apply`, { method: 'POST', body: JSON.stringify({ role, message }) }),
  withdraw: (id: string) => api(`/collab-projects/${id}/apply`, { method: 'DELETE' }),
  applications: (id: string) =>
    api<{ id: string; role: string; message: string; status: string; student: PublicStudent | null }[]>(
      `/collab-projects/${id}/applications`),
  respond: (pid: string, aid: string, approve: boolean) =>
    api(`/collab-projects/${pid}/applications/${aid}/respond`,
      { method: 'POST', body: JSON.stringify({ approve }) }),
  addTask: (id: string, title: string) =>
    api(`/collab-projects/${id}/tasks`, { method: 'POST', body: JSON.stringify({ title }) }),
  setTask: (pid: string, tid: string, status: string) =>
    api(`/collab-projects/${pid}/tasks/${tid}`, { method: 'PATCH', body: JSON.stringify({ status }) }),
  addUpdate: (id: string, body: string) =>
    api(`/collab-projects/${id}/updates`, { method: 'POST', body: JSON.stringify({ body }) }),
};

export interface Community {
  id: string; slug: string; name: string; description: string; topic: string;
  institution_id: string | null; is_official: boolean; member_count: number;
  post_count: number; is_member: boolean; my_role: string | null;
  members?: { role: string; student: PublicStudent | null }[];
}
export interface CommunityPost {
  id: string; community_id: string; kind: string; title: string; body: string;
  tags: string[]; author: PublicStudent | null; upvotes: number; comment_count: number;
  has_upvoted: boolean; is_bookmarked: boolean; created_at: string;
  comments?: { id: string; parent_id: string | null; body: string; is_answer: boolean;
    author: PublicStudent | null; created_at: string }[];
}

export const communities = {
  list: (q = '') => api<Community[]>(`/communities${qs({ q })}`),
  intelligence: () => api<Record<string, any>>('/community-intelligence'),
  suggestTags: (title: string, body: string) =>
    api<Record<string, any>>('/communities/suggest-tags', {
      method: 'POST', body: JSON.stringify({ title, body }),
    }),
  get: (id: string) => api<Community>(`/communities/${id}`),
  create: (body: Record<string, unknown>) =>
    api<Community>('/communities', { method: 'POST', body: JSON.stringify(body) }),
  join: (id: string) => api<Community>(`/communities/${id}/join`, { method: 'POST', body: '{}' }),
  leave: (id: string) => api(`/communities/${id}/leave`, { method: 'POST', body: '{}' }),
  posts: (id: string, params: Record<string, string | undefined>) =>
    api<CommunityPost[]>(`/communities/${id}/posts${qs(params)}`),
  createPost: (id: string, body: Record<string, unknown>) =>
    api<CommunityPost>(`/communities/${id}/posts`, { method: 'POST', body: JSON.stringify(body) }),
  post: (id: string) => api<CommunityPost>(`/posts/${id}`),
  comment: (id: string, body: string, isAnswer = false) =>
    api(`/posts/${id}/comments`, { method: 'POST', body: JSON.stringify({ body, is_answer: isAnswer }) }),
  upvote: (id: string) => api<{ has_upvoted: boolean }>(`/posts/${id}/upvote`, { method: 'POST', body: '{}' }),
  bookmark: (id: string) => api<{ is_bookmarked: boolean }>(`/posts/${id}/bookmark`, { method: 'POST', body: '{}' }),
  bookmarks: () => api<CommunityPost[]>('/bookmarks'),
  removePost: (id: string) => api(`/posts/${id}`, { method: 'DELETE' }),
  removeComment: (id: string) => api(`/comments/${id}`, { method: 'DELETE' }),
};

export interface StudyGroup {
  id: string; name: string; topic: string; description: string; goal: string;
  weekly_target: string; resources: string[]; is_public: boolean;
  owner: PublicStudent | null; member_count: number; is_member: boolean; is_owner: boolean;
  members?: { role: string; student: PublicStudent | null }[];
  checkins?: { id: string; author_name: string; note: string; minutes: number; created_at: string }[];
  total_minutes?: number;
  sessions?: { id: string; kind: string; title: string; scheduled_at: string; meeting_url: string | null }[];
}

export const studyGroups = {
  list: (params: Record<string, string | undefined>) =>
    api<StudyGroup[]>(`/study-groups${qs(params)}`),
  get: (id: string) => api<StudyGroup>(`/study-groups/${id}`),
  create: (body: Record<string, unknown>) =>
    api<StudyGroup>('/study-groups', { method: 'POST', body: JSON.stringify(body) }),
  join: (id: string) => api<StudyGroup>(`/study-groups/${id}/join`, { method: 'POST', body: '{}' }),
  leave: (id: string) => api(`/study-groups/${id}/leave`, { method: 'POST', body: '{}' }),
  invite: (id: string, userId: string) =>
    api(`/study-groups/${id}/invite`, { method: 'POST', body: JSON.stringify({ user_id: userId }) }),
  acceptInvite: (id: string) =>
    api<StudyGroup>(`/study-groups/${id}/accept-invite`, { method: 'POST', body: '{}' }),
  checkin: (id: string, note: string, minutes: number) =>
    api(`/study-groups/${id}/checkins`, { method: 'POST', body: JSON.stringify({ note, minutes }) }),
  session: (id: string, body: Record<string, unknown>) =>
    api(`/study-groups/${id}/sessions`, { method: 'POST', body: JSON.stringify(body) }),
  partners: (topic: string) => api<PublicStudent[]>(`/peer-partners?topic=${encodeURIComponent(topic)}`),
};

export interface AppEvent {
  id: string; title: string; description: string; category: string; mode: string;
  location: string | null; starts_at: string; ends_at: string | null;
  registration_deadline: string | null; external_url: string | null;
  capacity: number | null; verification_status: string;
  organizer: PublicStudent | null; institution_name: string | null;
  registered_count: number; my_registration: string | null; is_saved: boolean;
  is_organizer: boolean;
}

export const events = {
  list: (params: Record<string, string | undefined>) => api<AppEvent[]>(`/events${qs(params)}`),
  get: (id: string) => api<AppEvent>(`/events/${id}`),
  create: (body: Record<string, unknown>) =>
    api<AppEvent>('/events', { method: 'POST', body: JSON.stringify(body) }),
  register: (id: string) => api(`/events/${id}/register`, { method: 'POST', body: '{}' }),
  cancel: (id: string) => api(`/events/${id}/register`, { method: 'DELETE' }),
  save: (id: string) => api<{ is_saved: boolean }>(`/events/${id}/save`, { method: 'POST', body: '{}' }),
};

export interface ConversationItem {
  conversation_id: string; student: PublicStudent | null;
  last_message: string | null; last_at: string; unread: number;
}
export interface DirectMessage {
  id: string; sender_id: string; body: string; is_mine: boolean; created_at: string;
}

export const messaging = {
  conversations: () => api<{ unread: number; items: ConversationItem[] }>('/messages/conversations'),
  history: (id: string, limit = 50, offset = 0) => api<{ student: PublicStudent | null; messages: DirectMessage[]; total: number; has_more: boolean }>(`/messages/${id}?limit=${limit}&offset=${offset}`),
  send: (id: string, body: string) =>
    api(`/messages/${id}`, { method: 'POST', body: JSON.stringify({ body }) }),
};

export interface WeeklyGoal {
  id: string; title: string; category: string; target_count: number;
  progress_count: number; is_shared: boolean; completed: boolean;
}

export const accountability = {
  summary: () => api<{
    streak_days: number; minutes_last_7_days: number; dsa_sessions_last_7_days: number;
    goals: WeeklyGoal[]; goals_completed: number;
    recent_activity: { kind: string; note: string; minutes: number; date: string }[];
    partners: { student: PublicStudent; shared_goals: WeeklyGoal[] }[];
  }>('/accountability/summary'),
  createGoal: (body: Record<string, unknown>) =>
    api<WeeklyGoal>('/accountability/goals', { method: 'POST', body: JSON.stringify(body) }),
  progress: (id: string, increment = 1) =>
    api<WeeklyGoal>(`/accountability/goals/${id}/progress`,
      { method: 'POST', body: JSON.stringify({ increment }) }),
  deleteGoal: (id: string) => api(`/accountability/goals/${id}`, { method: 'DELETE' }),
  logActivity: (kind: string, note: string, minutes: number) =>
    api('/accountability/activity', { method: 'POST', body: JSON.stringify({ kind, note, minutes }) }),
  dashboard: () => api<{
    pending_connections: ConnectionItem[]; recommended_students: PublicStudent[];
    recommended_projects: CollabProject[]; communities: Community[];
    upcoming_events: AppEvent[]; weekly_goals: WeeklyGoal[]; streak_days: number;
    unread_notifications: number; unread_messages: number;
  }>('/ecosystem/dashboard'),
};

export interface Announcement {
  id: string; title: string; body: string; audience: string;
  is_active: boolean; created_at: string;
}

export const announcements = {
  list: () => api<Announcement[]>('/announcements'),
};
