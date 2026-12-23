import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { profileService, studentService } from '../api/services';
import { platform } from '../api/platform';
import { Notice, PageHeader } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { displayName, firstName } from '../utils/displayName';
import { CollegePicker, EcosystemDashboardWidgets } from './EcosystemPages';
import { announcements, eco, type College } from '../api/ecosystem';
import { journeyPercent, journeySteps, nextJourneyStep } from '../utils/onboarding';


function CompletenessRing({ value }: { value: number }) {
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="relative h-24 w-24" role="img" aria-label={`Profile ${value}% complete`}>
      <svg viewBox="0 0 84 84" className="h-24 w-24 -rotate-90">
        <circle cx="42" cy="42" r={radius} fill="none" stroke="#e2e8f0" strokeWidth="9" />
        <circle cx="42" cy="42" r={radius} fill="none" stroke="#4f46e5" strokeWidth="9"
          strokeLinecap="round" strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - value / 100)} />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-lg font-bold">{value}%</span>
    </div>
  );
}

function StudentDashboard() {
  const { user } = useAuth();
  const { data: profile, isLoading, error } = useQuery({
    queryKey: ['my-profile'],
    queryFn: profileService.mine,
  });
  const { data: gap } = useQuery({ queryKey: ['skill-gap', ''], queryFn: () => platform.skillGap() });
  const { data: roadmap } = useQuery({ queryKey: ['roadmap'], queryFn: platform.currentRoadmap });
  const { data: resumes } = useQuery({ queryKey: ['resumes'], queryFn: platform.resumes });
  const { data: interviewData } = useQuery({ queryKey: ['interviews'], queryFn: platform.interviews });
  const { data: anns } = useQuery({ queryKey: ['announcements'], queryFn: announcements.list });
  const { data: attempts } = useQuery({ queryKey: ['attempts'], queryFn: platform.attempts });
  if (isLoading) return <p className="text-slate-500">Loading your dashboard…</p>;
  if (error || !profile) return <p role="alert" className="card text-red-700">Could not load your profile. Please refresh.</p>;

  const nextSteps: string[] = [];
  if (!profile.institution_name) nextSteps.push('Find and select your college below — no join code needed.');
  if (profile.institution_name && profile.affiliation_status !== 'verified')
    nextSteps.push(`Your ${profile.institution_name} affiliation is ${profile.affiliation_status ?? 'unverified'} — request verification or enter a join code from the Colleges page.`);
  if (!profile.primary_target_role) nextSteps.push('Choose your primary target career role in your profile.');
  if (!profile.weekly_study_hours) nextSteps.push('Tell us how many hours a week you can study, so your future roadmap is realistic.');
  if (!profile.graduation_year) nextSteps.push('Add your graduation year.');

  return (
    <div className="space-y-6">
      <PageHeader title={`Hello, ${firstName(user)}`}
        subtitle={profile.institution_name
          ? `${profile.institution_name}${profile.department_name ? ` · ${profile.department_name}` : ''}`
          : 'Your career-readiness workspace'} />
      {(anns ?? []).slice(0, 3).map((a) => (
        <section key={a.id} className="card border-indigo-100 bg-indigo-50/50">
          <h2 className="font-semibold">{a.title}</h2>
          <p className="mt-1 text-sm text-slate-600">{a.body}</p>
        </section>
      ))}
      {(anns ?? []).length > 3 && (
        <Link to="/announcements" className="text-sm font-semibold text-indigo-600">
          View all {(anns ?? []).length} announcements →
        </Link>
      )}

      <JourneyChecklist steps={journeySteps({
        profileCompleteness: profile.profile_completeness,
        hasTargetRole: Boolean(profile.primary_target_role),
        hasResume: Boolean(resumes?.length),
        completedAssessments: (attempts ?? []).filter((a) => a.status === 'completed').length,
        hasRoadmap: Boolean(roadmap),
        completedInterviews: interviewData?.trend.length ?? 0,
      })} />
      <section className="grid gap-5 lg:grid-cols-3">
        <div className="card flex items-center gap-5">
          <CompletenessRing value={profile.profile_completeness} />
          <div>
            <h2 className="font-semibold">Profile completeness</h2>
            <p className="mt-1 text-sm text-slate-500">Computed from the fields you have actually filled in.</p>
            <Link to="/profile" className="mt-2 inline-block text-sm font-semibold text-indigo-600">Complete your profile →</Link>
          </div>
        </div>
        <div className="card">
          <h2 className="font-semibold">Target career role</h2>
          {profile.target_roles.length ? (
            <div className="mt-3 flex flex-wrap gap-2">
              {profile.target_roles.map((role) => (
                <span key={role} className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-medium text-indigo-700">{role}</span>
              ))}
            </div>
          ) : <p className="mt-2 text-sm text-slate-500">No primary role chosen yet.</p>}
          <p className="mt-3 text-sm text-slate-500">Take assessments to verify proficiency against these roles.</p>
        </div>
        <div className="card">
          <h2 className="font-semibold">Study capacity</h2>
          <p className="mt-2 text-3xl font-bold">{profile.weekly_study_hours ?? '—'}<span className="text-base font-medium text-slate-500"> hrs/week</span></p>
          <p className="mt-2 text-sm text-slate-500">Your roadmap is sized to this — no unrealistic schedules.</p>
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <div className="card">
          <h2 className="font-semibold">Education</h2>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between gap-4"><dt className="text-slate-500">Degree</dt><dd className="font-medium">{profile.degree ?? '—'}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-slate-500">Specialisation</dt><dd className="font-medium">{profile.specialisation ?? '—'}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-slate-500">Academic year</dt><dd className="font-medium">{profile.current_academic_year ?? '—'}{profile.current_semester ? ` · Semester ${profile.current_semester}` : ''}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-slate-500">Graduation</dt><dd className="font-medium">{profile.graduation_year ?? '—'}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-slate-500">Account</dt><dd className="font-medium">{user?.is_email_verified ? 'Email verified' : 'Email not verified'}</dd></div>
          </dl>
        </div>
        {!profile.institution_name ? <JoinInstitutionCard /> : (
          <div className="card">
            <h2 className="font-semibold">Career readiness (verified evidence)</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between gap-4"><dt className="text-slate-500">Verified coverage</dt>
                <dd className="font-medium">{gap ? `${gap.weighted_coverage_percent}%` : '—'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-500">Top gap</dt>
                <dd className="font-medium">{gap?.priority_gaps[0]?.skill ?? 'None'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-500">Roadmap progress</dt>
                <dd className="font-medium">{roadmap ? `${roadmap.progress_percent}%` : 'Not generated'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-500">Resume</dt>
                <dd className="font-medium">{resumes?.find((r) => r.is_active)?.filename ?? 'Not uploaded'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-500">Interviews completed</dt>
                <dd className="font-medium">{interviewData?.trend.length ?? 0}</dd></div>
            </dl>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link to="/skill-gap" className="btn-secondary !py-1.5">Skill gaps</Link>
              <Link to="/roadmap" className="btn-secondary !py-1.5">Roadmap</Link>
              <Link to="/assistant" className="btn-secondary !py-1.5">Ask assistant</Link>
            </div>
          </div>        )}
      </section>

      <EcosystemDashboardWidgets />
      <section className="card">
        <h2 className="font-semibold">Your next steps</h2>
        {nextSteps.length ? (
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
            {nextSteps.map((step) => <li key={step}>{step}</li>)}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-slate-600">Your profile is complete. Keep the cycle going: assess, analyse gaps, learn, practise, reassess.</p>
        )}
      </section>
    </div>
  );
}

function JourneyChecklist({ steps }: { steps: ReturnType<typeof journeySteps> }) {
  const next = nextJourneyStep(steps);
  const pct = journeyPercent(steps);
  return (
    <section className="card" aria-label="Your career journey">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Your career journey</h2>
        <p className="text-sm text-slate-500">{steps.filter((s) => s.done).length} of {steps.length} steps done</p>
      </div>
      <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-slate-100" role="progressbar"
        aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Journey progress">
        <div className="h-full rounded-full bg-indigo-600 transition-all" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-3 text-sm text-slate-600">
        How SkillBridge works: complete your profile, add resume evidence, pick a career, then verify
        skills through assessments. <strong>Verified</strong> means assessment-proven; resume-mentioned
        and self-reported skills are useful evidence but are never counted as verified.
        Gap = max(0, Required − Verified).
      </p>
      <ol className="mt-4 space-y-2">
        {steps.map((step, idx) => (
          <li key={step.id} className={`flex flex-wrap items-center gap-3 rounded-xl border px-3 py-2.5 ${
            next?.id === step.id ? 'border-indigo-200 bg-indigo-50/60' : 'border-slate-100'}`}>
            <span aria-hidden="true" className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
              step.done ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
              {step.done ? '✓' : idx + 1}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold">{step.title}{step.done ? ' — done' : ''}</span>
              <span className="block text-xs text-slate-500">{step.description}</span>
            </span>
            <Link to={step.to} className={next?.id === step.id ? 'btn-primary !py-1.5' : 'btn-secondary !py-1.5'}>
              {step.done ? 'Review' : step.cta}
            </Link>
          </li>
        ))}
      </ol>
      {next ? (
        <p className="mt-3 text-sm"><strong>Next action:</strong> {next.title.toLowerCase()} — {next.description}</p>
      ) : (
        <p className="mt-3 text-sm text-slate-600">Journey complete. Keep the cycle going: learn, practise, reassess to raise verified proficiency.</p>
      )}
    </section>
  );
}

function StaffDashboard() {
  const { user } = useAuth();
  const { data: anns } = useQuery({ queryKey: ['announcements'], queryFn: announcements.list });
  const { data: students, isLoading, error } = useQuery({
    queryKey: ['students'],
    queryFn: () => studentService.list({ limit: 200, offset: 0 }),
  });
  if (isLoading) return <p className="text-slate-500">Loading…</p>;
  if (error) return <p role="alert" className="card text-red-700">Could not load students.</p>;
  const list = students?.items ?? [];
  const total = students?.total ?? 0;
  const avg = list.length ? Math.round(list.reduce((s, x) => s + x.profile_completeness, 0) / list.length) : 0;
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold">Overview</h1>
        <p className="mt-1 text-slate-500">Welcome, {displayName(user)}. {user?.role === 'platform_admin'
          ? 'You have platform-wide visibility across all institutions.'
          : 'You only see students from your institution.'}</p>
      </header>
      <section className="grid gap-5 sm:grid-cols-2">
        <div className="card">
          <p className="text-sm font-medium text-slate-500">Students visible to you</p>
          <p className="mt-1 text-4xl font-bold">{total}</p>
        </div>
        <div className="card">
          <p className="text-sm font-medium text-slate-500">Average profile completeness (first {list.length} students)</p>
          <p className="mt-1 text-4xl font-bold">{avg}%</p>
          <p className="mt-1 text-sm text-slate-500">See Skill Analytics for department and gap breakdowns.</p>
        </div>
      </section>
      {(anns ?? []).length > 0 && (
        <section className="space-y-3" aria-label="Announcements">
          <h2 className="font-semibold">Announcements</h2>
          {(anns ?? []).slice(0, 3).map((a) => (
            <article key={a.id} className="card border-indigo-100 bg-indigo-50/50">
              <h3 className="font-semibold">{a.title}</h3>
              <p className="mt-1 text-sm text-slate-600">{a.body}</p>
            </article>
          ))}
          {(anns ?? []).length > 3 && (
            <Link to="/announcements" className="text-sm font-semibold text-indigo-600">
              View all {(anns ?? []).length} announcements →
            </Link>
          )}
        </section>
      )}
      <Link to="/students" className="btn-primary">View students</Link>
    </div>
  );
}

export function AnnouncementsPage() {
  const { data: anns, isLoading, error } = useQuery({
    queryKey: ['announcements'], queryFn: announcements.list,
  });
  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader title="Announcements"
        subtitle="Platform announcements for your audience, newest first." />
      {isLoading && <p className="text-slate-500">Loading announcements…</p>}
      {error && <Notice tone="error">Could not load announcements. Please refresh.</Notice>}
      {anns && anns.length === 0 && (
        <p className="card text-sm text-slate-500">No announcements yet.</p>
      )}
      {(anns ?? []).map((a) => (
        <article key={a.id} className="card">
          <h2 className="font-semibold">{a.title}</h2>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{a.body}</p>
          <p className="mt-2 text-xs text-slate-400">
            {new Date(a.created_at).toLocaleString()} · Audience: {a.audience}
          </p>
        </article>
      ))}
    </div>
  );
}

export default function DashboardPage() {
  const { user } = useAuth();
  return user?.role === 'student' ? <StudentDashboard /> : <StaffDashboard />;
}


function JoinInstitutionCard() {
  const queryClient = useQueryClient();
  const [college, setCollege] = useState<College | null>(null);
  const [code, setCode] = useState('');
  const [message, setMessage] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['my-profile'] });
  return (
    <div className="card">
      <h2 className="font-semibold">Find your college</h2>
      <p className="mt-1 text-sm text-slate-500">
        Search and select your college to join its student community. Your affiliation stays
        unverified until your college confirms it — a join code is optional.
      </p>
      <div className="mt-4 space-y-3">
        <CollegePicker selected={college} onSelect={setCollege} />
        <button type="button" className="btn-primary" disabled={!college || busy}
          onClick={async () => {
            if (!college) return;
            setBusy(true); setMessage(null);
            try {
              await eco.selectCollege(college.id);
              setMessage({ tone: 'success', text: 'College selected. Request verification from the Colleges page when ready.' });
              refresh();
            } catch (err) {
              setMessage({ tone: 'error', text: err instanceof Error ? err.message : 'Could not select college' });
            } finally { setBusy(false); }
          }}>{busy ? 'Selecting…' : 'Select this college'}</button>
        <form className="flex flex-wrap gap-3" onSubmit={async (e) => {
          e.preventDefault(); setBusy(true); setMessage(null);
          try {
            await profileService.joinInstitution(code.trim());
            setMessage({ tone: 'success', text: 'College linked and verified with your join code.' });
            refresh();
          } catch (err) {
            setMessage({ tone: 'error', text: err instanceof Error ? err.message : 'Could not join' });
          } finally { setBusy(false); }
        }}>
          <label className="sr-only" htmlFor="join-code">College join code (optional)</label>
          <input id="join-code" className="input max-w-[220px]" placeholder="Join code (optional)"
            value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="btn-secondary" disabled={busy || !code.trim()}>Verify with code</button>
        </form>
        <Link to="/colleges" className="text-sm font-semibold text-indigo-600">
          Browse colleges or request a missing one →
        </Link>
      </div>
      {message && <div className="mt-3"><Notice tone={message.tone}>{message.text}</Notice></div>}
    </div>
  );
}
