import { api } from './client';
import type {
  Department,
  Institution,
  SessionInfo,
  StaffMember,
  StudentPage,
  StudentProfile,
} from '../types';

/** Typed API service layer — pages call these, never raw fetch paths. */
export const profileService = {
  mine: () => api<StudentProfile>('/students/me/profile'),
  update: (body: Record<string, unknown>) =>
    api<StudentProfile>('/students/me/profile', { method: 'PUT', body: JSON.stringify(body) }),
  byId: (userId: string) => api<StudentProfile>(`/students/${userId}/profile`),
  joinInstitution: (joinCode: string) =>
    api<StudentProfile>('/institutions/join', {
      method: 'POST',
      body: JSON.stringify({ join_code: joinCode }),
    }),
};

export const studentService = {
  list: (params: { search?: string; departmentId?: string; limit: number; offset: number }) => {
    const query = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) });
    if (params.search) query.set('search', params.search);
    if (params.departmentId) query.set('department_id', params.departmentId);
    return api<StudentPage>(`/students?${query.toString()}`);
  },
};

export const institutionService = {
  list: () => api<Institution[]>('/institutions'),
  create: (body: { name: string; code: string; city?: string; state?: string }) =>
    api<Institution>('/institutions', { method: 'POST', body: JSON.stringify(body) }),
  update: (id: string, body: { name?: string; city?: string; state?: string }) =>
    api<Institution>(`/institutions/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  rotateJoinCode: (id: string) =>
    api<Institution>(`/institutions/${id}/rotate-join-code`, { method: 'POST', body: '{}' }),
  departments: (institutionId: string) =>
    api<Department[]>(`/institutions/${institutionId}/departments`),
  createDepartment: (institutionId: string, body: { name: string; code: string }) =>
    api<Department>(`/institutions/${institutionId}/departments`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  staff: (institutionId: string) => api<StaffMember[]>(`/institutions/${institutionId}/staff`),
  createStaff: (
    institutionId: string,
    body: { email: string; password: string; full_name: string; role: string },
  ) =>
    api(`/institutions/${institutionId}/staff`, { method: 'POST', body: JSON.stringify(body) }),
  removeStaff: (institutionId: string, userId: string) =>
    api(`/institutions/${institutionId}/staff/${userId}`, { method: 'DELETE' }),
  assignStaff: (
    institutionId: string,
    body: { email: string; role: string; department_id?: string },
  ) =>
    api(`/institutions/${institutionId}/staff/assign`, {
      method: 'POST', body: JSON.stringify(body),
    }),
  updateDepartment: (
    institutionId: string, departmentId: string, body: { name: string; code: string },
  ) =>
    api<Department>(`/institutions/${institutionId}/departments/${departmentId}`, {
      method: 'PATCH', body: JSON.stringify(body),
    }),
};

export const accountService = {
  sessions: () => api<SessionInfo[]>('/auth/sessions'),
  revokeSession: (id: string) => api(`/auth/sessions/${id}`, { method: 'DELETE' }),
  revokeAllSessions: () => api('/auth/sessions', { method: 'DELETE' }),
  resendVerification: () =>
    api<{ detail: string; dev_verification_token?: string }>('/auth/resend-verification', {
      method: 'POST',
      body: '{}',
    }),
  verifyEmail: (token: string) =>
    api<{ detail: string }>('/auth/verify-email', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }, false),
  resetPassword: (token: string, newPassword: string) =>
    api<{ detail: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    }, false),
  changePassword: (currentPassword: string, newPassword: string) =>
    api('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  exportData: () => api<unknown>('/users/me/export'),
  deleteAccount: (password: string) =>
    api('/users/me', { method: 'DELETE', body: JSON.stringify({ password }) }),
};
