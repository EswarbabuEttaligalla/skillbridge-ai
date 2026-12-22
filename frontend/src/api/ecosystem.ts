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
