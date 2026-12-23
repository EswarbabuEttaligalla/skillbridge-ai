import type { Role } from '../types';

export const ROLE_FALLBACK_NAME: Record<Role, string> = {
  student: 'Student',
  placement_officer: 'Placement Officer',
  college_admin: 'College Administrator',
  platform_admin: 'Platform Administrator',
};

/** Display name with fallback for legacy accounts whose full_name is empty. */
export function displayName(
  user: { full_name?: string | null; email?: string | null; role?: Role } | null | undefined,
): string {
  const name = user?.full_name?.trim();
  if (name) return name;
  if (user?.role) return ROLE_FALLBACK_NAME[user.role];
  return user?.email?.trim() || 'User';
}

export function firstName(
  user: { full_name?: string | null; email?: string | null; role?: Role } | null | undefined,
): string {
  return displayName(user).split(' ')[0];
}
