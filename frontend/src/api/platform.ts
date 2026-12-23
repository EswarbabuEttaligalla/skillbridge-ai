import { api, getAccessToken } from './client';

export interface Resume {
  id: string; filename: string; status: string; is_active: boolean;
  error: string | null; quality_score: number | null; skills_mentioned: string[];
  created_at: string | null;
  extraction?: Record<string, unknown> | null;
  analysis?: null | {
    quality_score: number; score_meaning: string;
    checks: Array<{ check: string; passed: boolean; detail: string; suggestion: string }>;
    strengths: string[]; improvements: string[]; vague_statements: string[];
    weak_project_descriptions: string[]; note: string;
  };
}
export interface JobDescription {
  id: string; title: string; company: string | null; raw_text: string;
  parsed: { required_skills: string[]; preferred_skills: string[];
            experience_years_mentioned: number[]; education_keywords: string[] };
}
export interface Comparison {
  id: string; report: {
    required_skill_coverage_percent: number; preferred_skill_coverage_percent: number;
    matched_required_skills: string[]; missing_required_skills: string[];
    matched_preferred_skills: string[]; missing_preferred_skills: string[];
    suggestions: string[]; note: string;
    engine?: string;
    semantic_required_coverage_percent?: number;
    semantic_preferred_coverage_percent?: number;
    semantic_note?: string;
    match_explanations?: Array<{
      skill: string; kind: string; strength: number; match_type: string;
      evidence: string | null; section: string | null; via: string | null;
      explanation: string;
    }>;
  };
}
export interface GapItem {
  skill: string; required_proficiency: number; verified_proficiency: number | null;
  gap: number; status: string; is_preferred: boolean; priority_score: number;
  explanation: string; resource_title: string | null; resource_url: string | null;
  evidence: Array<{ type: string; proficiency: number; confidence: number }>;
}
export interface GapReport {
  career_role: string; formula: string; verified_skill_count: number;
  total_skill_count: number; weighted_coverage_percent: number; readiness_note: string;
  strengths: GapItem[]; priority_gaps: GapItem[]; items: GapItem[];
}
export interface Career {
  id: string; name: string; description: string; fundamentals: string[];
  requirements: Array<{ skill: string; required_proficiency: number; is_preferred: boolean; weight?: number }>;
}
export interface Attempt {
  id: string; category: string; status: string; total_questions: number;
  answered: number; current_difficulty: number; score_percent: number | null;
  topic_scores: Record<string, number>;
}
export interface Question {
  id: string; category: string; skill: string; question_type: string;
  difficulty: number; prompt: string; options: string[];
}
export interface Roadmap {
  id: string; career_role: string; weekly_hours: number; progress_percent: number;
  completed_tasks: number; total_tasks: number;
  weeks: Array<{ week: number; tasks: Array<{
    id: string; day_label: string; title: string; skill: string; task_type: string;
    estimated_hours: number; resource_title: string | null; resource_url: string | null;
    status: string;
  }> }>;
}
export interface Interview {
  id: string; category: string; difficulty: string; status: string;
  overall_score: number | null;
  feedback: { weak_topics?: string[]; recommended_revision?: string[]; note?: string };
  questions?: Array<{ id: string; position: number; prompt: string; question_type: string;
                      answer: string | null; score: number | null;
                      evaluation: Record<string, unknown> }>;
}
export interface ProjectRec {
  id: string; title: string; category: string; difficulty: string;
  problem_statement: string; use_case: string; technologies: string[];
  required_skills: string[]; milestones: string[]; deliverables: string[];
  learning_objectives: string[]; student_status: string | null;
  progress_percent: number; github_url: string | null;
  recommendation?: { score: number; reason: string; gap_skills_addressed: string[] };
}
export interface Citation {
  index: number; title: string; source_type: string; personal: boolean; relevance: number;
}
export interface Conversation {
  id: string; title: string;
  messages?: Array<{ id: string; role: string; content: string; citations: Citation[] }>;
}

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';

export async function uploadResume(file: File): Promise<Resume> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_URL}/resumes`, {
    method: 'POST', credentials: 'include', body: form,
    headers: getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {},
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Upload failed (${res.status})`);
  }
  return res.json();
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const res = await fetch(`${API_URL}${path}`, {
    credentials: 'include',
    headers: getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {},
  });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = filename; link.click();
  URL.revokeObjectURL(url);
}

export const platform = {
  resumes: () => api<Resume[]>('/resumes'),
  resume: (id: string) => api<Resume>(`/resumes/${id}`),
  activateResume: (id: string) => api<Resume>(`/resumes/${id}/activate`, { method: 'POST', body: '{}' }),
  reprocessResume: (id: string) => api<Resume>(`/resumes/${id}/reprocess`, { method: 'POST', body: '{}' }),
  deleteResume: (id: string) => api(`/resumes/${id}`, { method: 'DELETE' }),
  jobDescriptions: () => api<JobDescription[]>('/job-descriptions'),
  createJobDescription: (body: { title: string; company?: string; raw_text: string }) =>
    api<JobDescription>('/job-descriptions', { method: 'POST', body: JSON.stringify(body) }),
  deleteJobDescription: (id: string) => api(`/job-descriptions/${id}`, { method: 'DELETE' }),
  compare: (resumeId: string, jdId: string) =>
    api<Comparison>('/resume-comparisons', {
      method: 'POST', body: JSON.stringify({ resume_id: resumeId, job_description_id: jdId }),
    }),
  careers: () => api<Career[]>('/careers'),
  updateCareerRequirement: (
    roleName: string,
    body: { skill: string; required_proficiency: number; is_preferred: boolean; weight: number },
  ) =>
    api(`/careers/${encodeURIComponent(roleName)}/requirements`, {
      method: 'PUT', body: JSON.stringify(body),
    }),
  taxonomy: () => api<Array<{ category: string; skills: Array<{ name: string }> }>>('/skills/taxonomy'),
  mySkills: () => api<{ skills: Array<{ skill: string; verified_proficiency: number | null;
    evidence: Array<{ type: string; proficiency: number; confidence: number }> }>; note: string }>('/students/me/skills'),
  selfReport: (skill: string, proficiency: number) =>
    api('/students/me/skills/self-reported', { method: 'POST', body: JSON.stringify({ skill, proficiency }) }),
  skillGap: (role?: string) => api<GapReport>(`/students/me/skill-gap${role ? `?role=${encodeURIComponent(role)}` : ''}`),
  adaptiveLearning: () => api<Record<string, any>>('/learning/adaptive'),
  compareCareers: (roles: string[]) =>
    api<{ roles: Array<{ career_role: string; weighted_coverage_percent: number; top_gaps: string[] }>;
          transferable_skills: string[] }>(`/careers/compare?roles=${encodeURIComponent(roles.join(','))}`),
  assessmentCategories: () => api<{ categories: string[] }>('/assessments/categories'),
  startAttempt: (category: string, total: number) =>
    api<Attempt>('/assessments/attempts', { method: 'POST', body: JSON.stringify({ category, total_questions: total }) }),
  nextQuestion: (attemptId: string) =>
    api<{ attempt: Attempt; question: Question | null }>(`/assessments/attempts/${attemptId}/next`),
  answer: (attemptId: string, questionId: string, answer: string) =>
    api<{ correct: boolean; score: number; feedback: Record<string, unknown>;
          attempt: Attempt; completed: boolean }>(
      `/assessments/attempts/${attemptId}/answers`,
      { method: 'POST', body: JSON.stringify({ question_id: questionId, answer }) }),
  attempts: () => api<Attempt[]>('/assessments/attempts'),
  currentRoadmap: () => api<Roadmap | null>('/roadmaps/current'),
  generateRoadmap: (careerRole?: string, weeklyHours?: number) =>
    api<Roadmap>('/roadmaps/generate', {
      method: 'POST', body: JSON.stringify({ career_role: careerRole, weekly_hours: weeklyHours }),
    }),
  updateTask: (taskId: string, status: string) =>
    api<Roadmap>(`/roadmaps/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify({ status }) }),
  interviewCategories: () => api<{ categories: string[] }>('/interviews/categories'),
  startInterview: (category: string, difficulty: string, careerRole?: string) =>
    api<Interview>('/interviews', {
      method: 'POST', body: JSON.stringify({ category, difficulty, career_role: careerRole }),
    }),
  answerInterview: (interviewId: string, questionId: string, answer: string) =>
    api<Interview>(`/interviews/${interviewId}/answers`, {
      method: 'POST', body: JSON.stringify({ question_id: questionId, answer }),
    }),
  getInterview: (id: string) => api<Interview>(`/interviews/${id}`),
  interviewCoach: () => api<Record<string, any>>('/interviews/coach'),
  interviews: () => api<{ interviews: Interview[];
    trend: Array<{ date: string; category: string; score: number }> }>('/interviews'),
  recommendations: () => api<{ target_role: string; projects: ProjectRec[] }>('/projects/recommendations'),
  updateProject: (id: string, body: Record<string, unknown>) =>
    api<ProjectRec>(`/projects/${id}/mine`, { method: 'PUT', body: JSON.stringify(body) }),
  mentor: () => api<Record<string, any>>('/assistant/mentor'),
  mentorAsk: (question: string, history: string[] = []) =>
    api<Record<string, any>>('/assistant/mentor/ask', {
      method: 'POST', body: JSON.stringify({ question, history }),
    }),
  conversations: () => api<Conversation[]>('/assistant/conversations'),
  createConversation: () => api<Conversation>('/assistant/conversations', { method: 'POST', body: '{}' }),
  conversation: (id: string) => api<Conversation>(`/assistant/conversations/${id}`),
  deleteConversation: (id: string) => api(`/assistant/conversations/${id}`, { method: 'DELETE' }),
  chat: (id: string, message: string) =>
    api<{ answer: string; citations: Citation[]; conversation: Conversation }>(
      `/assistant/conversations/${id}/messages`,
      { method: 'POST', body: JSON.stringify({ message }) }),
  analytics: (departmentId?: string) =>
    api<Record<string, any>>(`/analytics/overview${departmentId ? `?department_id=${departmentId}` : ''}`),
  adminOverview: () => api<Record<string, number>>('/admin/overview'),
  productAnalytics: () => api<Record<string, any>>('/admin/product-analytics'),
  adminUsers: (params: { search?: string; role?: string; limit?: number; offset?: number } = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)); });
    return api<{ total: number; items: Array<Record<string, any>> }>(`/admin/users?${q}`);
  },
  auditLogs: (params: { q?: string; limit?: number; offset?: number } = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)); });
    return api<{ total: number; items: Array<Record<string, any>> }>(`/admin/audit-logs?${q}`);
  },
  adminConfig: () => api<Record<string, any>>('/admin/configuration'),
  adminSystem: () => api<Record<string, any>>('/admin/system'),
  adminCollegeRequests: (params: { status?: string; q?: string; limit?: number; offset?: number } = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)); });
    return api<{ total: number; items: Array<Record<string, any>> }>(`/admin/college-requests?${q}`);
  },
  decideCollegeRequest: (id: string, approve: boolean, reason?: string) =>
    api(`/admin/college-requests/${id}/decide`, {
      method: 'POST', body: JSON.stringify({ approve, reason: reason || undefined }),
    }),
  adminReports: (status?: string) =>
    api<{ total: number; items: Array<Record<string, any>> }>(
      `/admin/reports${status ? `?status=${status}` : ''}`),
  decideReport: (id: string, status: string, note?: string) =>
    api(`/admin/reports/${id}/decide`, {
      method: 'POST', body: JSON.stringify({ status, note: note || undefined }),
    }),
  setUserStatus: (id: string, isActive: boolean, reason?: string) =>
    api(`/admin/users/${id}/status`, {
      method: 'PATCH', body: JSON.stringify({ is_active: isActive, reason: reason || undefined }),
    }),
  createAnnouncement: (body: { title: string; body: string; audience: string }) =>
    api('/admin/announcements', { method: 'POST', body: JSON.stringify(body) }),
  adminAnnouncements: (params: { limit?: number; offset?: number } = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined) q.set(k, String(v)); });
    return api<{ total: number; items: Array<{ id: string; title: string; body: string;
      audience: string; is_active: boolean; created_at: string }> }>(`/admin/announcements?${q}`);
  },
  deactivateAnnouncement: (id: string) =>
    api(`/admin/announcements/${id}`, { method: 'DELETE' }),
  adminEvents: (verificationStatus?: string) =>
    api<{ total: number; items: Array<Record<string, any>> }>(
      `/admin/events${verificationStatus ? `?verification_status=${verificationStatus}` : ''}`),
  verifyEvent: (id: string) => api(`/events/${id}/verify`, { method: 'POST', body: '{}' }),
  removeEvent: (id: string) => api(`/admin/events/${id}`, { method: 'DELETE' }),
};
