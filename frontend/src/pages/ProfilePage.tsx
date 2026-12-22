import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { institutionService, profileService } from '../api/services';
import { Notice, PageHeader } from '../components/ui';
import { PublicProfileEditor } from './EcosystemPages';

export const TARGET_ROLE_OPTIONS = [
  'Software Developer', 'Backend Developer', 'Frontend Developer', 'Full Stack Developer',
  'Data Analyst', 'Data Scientist', 'Machine Learning Engineer', 'AI Engineer',
  'DevOps Engineer', 'Cloud Engineer', 'Cybersecurity Analyst',
];

const schema = z.object({
  full_name: z.string().min(2),
  phone: z.string().optional(),
  degree: z.string().optional(),
  specialisation: z.string().optional(),
  current_academic_year: z.coerce.number().int().min(1).max(6).optional().or(z.literal('')),
  current_semester: z.coerce.number().int().min(1).max(12).optional().or(z.literal('')),
  primary_target_role: z.string().optional(),
  preferred_domains: z.string().optional(),
  career_interests: z.string().max(2000).optional(),
  preferred_learning_format: z.string().optional(),
  preparation_goals: z.string().max(2000).optional(),
  target_preparation_months: z.coerce.number().int().min(1).max(36).optional().or(z.literal('')),
  profile_photo_url: z.string().url().optional().or(z.literal('')),
  graduation_year: z.coerce.number().int().min(2000).max(2100).optional().or(z.literal('')),
  bio: z.string().max(2000).optional(),
  weekly_study_hours: z.coerce.number().int().min(1).max(80).optional().or(z.literal('')),
  github_url: z.string().url().optional().or(z.literal('')),
  linkedin_url: z.string().url().optional().or(z.literal('')),
  portfolio_url: z.string().url().optional().or(z.literal('')),
  department_id: z.string().optional(),
});
type FormValues = z.infer<typeof schema>;

export default function ProfilePage() {
  const queryClient = useQueryClient();
  const [secondaryRoles, setSecondaryRoles] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const { data: profile, isLoading, error } = useQuery({
    queryKey: ['my-profile'],
    queryFn: profileService.mine,
  });
  const { data: departments } = useQuery({
    queryKey: ['departments', profile?.institution_id],
    queryFn: () => institutionService.departments(profile!.institution_id!),
    enabled: !!profile?.institution_id,
  });

  const { register, handleSubmit, reset, formState: { errors, isDirty } } =
    useForm<FormValues>({ resolver: zodResolver(schema) });

  useEffect(() => {
    if (profile) {
      setSecondaryRoles(profile.secondary_target_roles);
      reset({
        full_name: profile.full_name,
        phone: profile.phone ?? '', degree: profile.degree ?? '',
        specialisation: profile.specialisation ?? '',
        current_academic_year: profile.current_academic_year ?? '',
        current_semester: profile.current_semester ?? '',
        primary_target_role: profile.primary_target_role ?? '',
        preferred_domains: profile.preferred_domains.join(', '),
        career_interests: profile.career_interests ?? '',
        preferred_learning_format: profile.preferred_learning_format ?? '',
        preparation_goals: profile.preparation_goals ?? '',
        target_preparation_months: profile.target_preparation_months ?? '',
        profile_photo_url: profile.profile_photo_url ?? '',
        graduation_year: profile.graduation_year ?? '',
        bio: profile.bio ?? '',
        weekly_study_hours: profile.weekly_study_hours ?? '',
        github_url: profile.github_url ?? '', linkedin_url: profile.linkedin_url ?? '',
        portfolio_url: profile.portfolio_url ?? '',
        department_id: profile.department_id ?? '',
      });
    }
  }, [profile, reset]);

  const mutation = useMutation({
    mutationFn: (values: FormValues) => profileService.update({
        full_name: values.full_name,
        phone: values.phone || null, degree: values.degree || null,
        specialisation: values.specialisation || null,
        current_academic_year: values.current_academic_year === '' || values.current_academic_year === undefined ? null : values.current_academic_year,
        current_semester: values.current_semester === '' || values.current_semester === undefined ? null : values.current_semester,
        primary_target_role: values.primary_target_role || null,
        secondary_target_roles: secondaryRoles,
        preferred_domains: (values.preferred_domains ?? '').split(',').map((d) => d.trim()).filter(Boolean),
        career_interests: values.career_interests || null,
        preferred_learning_format: values.preferred_learning_format || null,
        preparation_goals: values.preparation_goals || null,
        target_preparation_months: values.target_preparation_months === '' || values.target_preparation_months === undefined ? null : values.target_preparation_months,
        profile_photo_url: values.profile_photo_url || null,
        graduation_year: values.graduation_year === '' || values.graduation_year === undefined ? null : values.graduation_year,
        bio: values.bio || null,
        weekly_study_hours: values.weekly_study_hours === '' || values.weekly_study_hours === undefined ? null : values.weekly_study_hours,
        github_url: values.github_url || null, linkedin_url: values.linkedin_url || null,
        portfolio_url: values.portfolio_url || null,
        department_id: values.department_id || null,
    }),
    onSuccess: () => {
      setNotice('Profile saved.');
      queryClient.invalidateQueries({ queryKey: ['my-profile'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not save profile'),
  });

  const toggleRole = (role: string) =>
    setSecondaryRoles((current) => current.includes(role) ? current.filter((r) => r !== role) : [...current, role].slice(0, 4));
  const hasUnsaved = isDirty
    || (profile ? JSON.stringify(secondaryRoles) !== JSON.stringify(profile.secondary_target_roles) : false);
  useEffect(() => {
    if (!hasUnsaved) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [hasUnsaved]);

  if (isLoading) return <p className="text-slate-500">Loading your profile…</p>;
  if (error || !profile) return <p role="alert" className="card text-red-700">Could not load your profile.</p>;

  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="My Profile"
        subtitle={`${profile.institution_name ? `Institution: ${profile.institution_name}. ` : 'Not linked to an institution yet — add your join code from the dashboard. '}Profile completeness: ${profile.profile_completeness}%. Self-reported details help personalise guidance; they are not verified skill scores.`} />

      <form className="card space-y-5" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="full_name">Full name</label>
            <input id="full_name" className="input" {...register('full_name')} />
            {errors.full_name && <p className="mt-1 text-sm text-red-600">{errors.full_name.message}</p>}
          </div>
          <div>
            <label className="label" htmlFor="phone">Phone</label>
            <input id="phone" className="input" {...register('phone')} />
          </div>
          <div>
            <label className="label" htmlFor="degree">Degree</label>
            <input id="degree" className="input" placeholder="B.Tech, B.Sc, MCA…" {...register('degree')} />
          </div>
          <div>
            <label className="label" htmlFor="specialisation">Specialisation</label>
            <input id="specialisation" className="input" placeholder="e.g. Artificial Intelligence" {...register('specialisation')} />
          </div>
          <div>
            <label className="label" htmlFor="current_academic_year">Current academic year</label>
            <input id="current_academic_year" type="number" min={1} max={6} className="input" {...register('current_academic_year')} />
          </div>
          <div>
            <label className="label" htmlFor="current_semester">Current semester</label>
            <input id="current_semester" type="number" min={1} max={12} className="input" {...register('current_semester')} />
          </div>
          <div>
            <label className="label" htmlFor="graduation_year">Graduation year</label>
            <input id="graduation_year" type="number" className="input" {...register('graduation_year')} />
            {errors.graduation_year && <p className="mt-1 text-sm text-red-600">Enter a valid year</p>}
          </div>
          {departments && departments.length > 0 && (
            <div>
              <label className="label" htmlFor="department_id">Department</label>
              <select id="department_id" className="input" {...register('department_id')}>
                <option value="">Select department</option>
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.code})</option>)}
              </select>
            </div>
          )}
          <div>
            <label className="label" htmlFor="weekly_study_hours">Study hours per week</label>
            <input id="weekly_study_hours" type="number" min={1} max={80} className="input" {...register('weekly_study_hours')} />
            {errors.weekly_study_hours && <p className="mt-1 text-sm text-red-600">Between 1 and 80</p>}
          </div>
        </div>

        <fieldset>
          <legend className="label">Career preferences</legend>
          <div className="mb-4 max-w-md">
            <label className="label" htmlFor="primary_target_role">Primary target role</label>
            <select id="primary_target_role" className="input" {...register('primary_target_role')}>
              <option value="">Select your primary target role</option>
              {TARGET_ROLE_OPTIONS.map((role) => <option key={role} value={role}>{role}</option>)}
            </select>
          </div>
          <p className="label">Secondary target roles <span className="font-normal text-slate-400">(up to 4)</span></p>
          <div className="flex flex-wrap gap-2">
            {TARGET_ROLE_OPTIONS.map((role) => (
              <button type="button" key={role} aria-pressed={secondaryRoles.includes(role)} onClick={() => toggleRole(role)}
                className={`rounded-full border px-3.5 py-1.5 text-sm font-medium transition ${
                  secondaryRoles.includes(role)
                    ? 'border-indigo-600 bg-indigo-600 text-white'
                    : 'border-slate-300 bg-white text-slate-600 hover:border-indigo-400'}`}>
                {role}
              </button>
            ))}
          </div>
        </fieldset>

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="preferred_domains">Preferred technical domains</label>
            <input id="preferred_domains" className="input" placeholder="Web Development, Databases, ML"
              {...register('preferred_domains')} />
            <p className="mt-1 text-xs text-slate-400">Separate domains with commas.</p>
          </div>
          <div>
            <label className="label" htmlFor="preferred_learning_format">Preferred learning format</label>
            <select id="preferred_learning_format" className="input" {...register('preferred_learning_format')}>
              <option value="">No preference</option>
              <option value="video">Video courses</option>
              <option value="reading">Reading / documentation</option>
              <option value="hands_on_projects">Hands-on projects</option>
              <option value="live_classes">Live classes</option>
              <option value="mixed">Mixed</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="target_preparation_months">Target preparation duration (months)</label>
            <input id="target_preparation_months" type="number" min={1} max={36} className="input"
              {...register('target_preparation_months')} />
          </div>
          <div>
            <label className="label" htmlFor="profile_photo_url">Profile photo URL</label>
            <input id="profile_photo_url" className="input" placeholder="https://…" {...register('profile_photo_url')} />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="career_interests">Career interests</label>
          <textarea id="career_interests" rows={2} className="input"
            placeholder="What kinds of problems or industries interest you?" {...register('career_interests')} />
        </div>
        <div>
          <label className="label" htmlFor="preparation_goals">Preparation goals</label>
          <textarea id="preparation_goals" rows={2} className="input"
            placeholder="e.g. Placement-ready for backend roles by final year" {...register('preparation_goals')} />
        </div>
        <div>
          <label className="label" htmlFor="bio">About you</label>
          <textarea id="bio" rows={4} className="input" placeholder="What have you built, studied, or interned in?" {...register('bio')} />
        </div>

        <div className="grid gap-5 sm:grid-cols-3">
          <div><label className="label" htmlFor="github_url">GitHub URL</label><input id="github_url" className="input" {...register('github_url')} /></div>
          <div><label className="label" htmlFor="linkedin_url">LinkedIn URL</label><input id="linkedin_url" className="input" {...register('linkedin_url')} /></div>
          <div><label className="label" htmlFor="portfolio_url">Portfolio URL</label><input id="portfolio_url" className="input" {...register('portfolio_url')} /></div>
        </div>

        {notice && <Notice tone={notice === 'Profile saved.' ? 'success' : 'error'}>{notice}</Notice>}
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn-primary" disabled={mutation.isPending || !hasUnsaved}>
            {mutation.isPending ? 'Saving…' : 'Save profile'}
          </button>
          {hasUnsaved && <span className="text-sm font-medium text-amber-700">Unsaved changes</span>}
        </div>
      </form>
      <PublicProfileEditor profile={profile} />
    </div>
  );
}
