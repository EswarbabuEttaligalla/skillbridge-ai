export type Role = 'student' | 'placement_officer' | 'college_admin' | 'platform_admin';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  is_email_verified: boolean;
  must_change_password?: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
  dev_verification_token?: string | null;
}

export interface StudentProfile {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  phone: string | null;
  degree: string | null;
  specialisation: string | null;
  graduation_year: number | null;
  current_academic_year: number | null;
  current_semester: number | null;
  bio: string | null;
  target_roles: string[];
  primary_target_role: string | null;
  secondary_target_roles: string[];
  preferred_domains: string[];
  career_interests: string | null;
  preferred_learning_format: string | null;
  preparation_goals: string | null;
  target_preparation_months: number | null;
  weekly_study_hours: number | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
  profile_photo_url: string | null;
  institution_id: string | null;
  institution_name: string | null;
  affiliation_status: string | null;
  display_name: string | null; headline: string | null;
  achievements: string[]; certifications: string[]; learning_interests: string[];
  availability: string | null; is_public: boolean; visibility: Record<string, boolean>;
  department_id: string | null;
  department_name: string | null;
  profile_completeness: number;
  updated_at: string;
}

export interface StudentListItem {
  user_id: string;
  full_name: string;
  email: string;
  institution_id: string | null;
  institution_name: string | null;
  department_id: string | null;
  department_name: string | null;
  graduation_year: number | null;
  target_roles: string[];
  primary_target_role: string | null;
  profile_completeness: number;
}

export interface StudentPage {
  items: StudentListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface StaffMember {
  user_id: string;
  full_name: string;
  email: string;
  role: Role;
  department_id: string | null;
  department_name: string | null;
  is_active: boolean;
}

export interface SessionInfo {
  id: string;
  created_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface Institution {
  id: string;
  name: string;
  code: string;
  join_code: string | null;
  city: string | null;
  state: string | null;
  is_active: boolean;
}

export interface Department {
  id: string;
  institution_id: string;
  name: string;
  code: string;
}
