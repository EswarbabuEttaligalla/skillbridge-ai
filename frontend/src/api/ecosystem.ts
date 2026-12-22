import { api } from './client';

export interface College {
  id: string; name: string; code: string; university: string | null;
  city: string | null; state: string | null; country: string | null;
  institution_type: string | null; website_url: string | null;
  logo_url: string | null; description: string | null; student_count: number;
}

export interface CollegeRequest {
  id: string; name: string; city: string | null; state: string | null;
  status: string; institution_id: string | null; created_at: string;
}

const qs = (params: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
};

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
  report: (targetType: string, targetId: string, reason: string) =>
    api('/reports', { method: 'POST', body: JSON.stringify({ target_type: targetType, target_id: targetId, reason }) }),
  notifications: () => api<{ unread: number; items: AppNotification[] }>('/notifications'),
  readAll: () => api('/notifications/read-all', { method: 'POST', body: '{}' }),
  readOne: (id: string) => api(`/notifications/${id}/read`, { method: 'POST', body: '{}' }),
  prefs: () => api<{ muted_kinds: string[] }>('/notifications/preferences'),
  setPrefs: (muted: string[]) =>
    api('/notifications/preferences', { method: 'PUT', body: JSON.stringify({ muted_kinds: muted }) }),
};
