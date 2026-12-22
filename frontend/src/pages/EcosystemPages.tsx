import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { eco, type College } from '../api/ecosystem';
import { EmptyState, Notice, PageHeader } from '../components/ui';

export function CollegePicker({ onSelect, selected }: {
  onSelect: (c: College | null) => void; selected: College | null;
}) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState<College[]>([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (q.trim().length < 2) { setResults([]); return; }
    const t = setTimeout(() => {
      eco.colleges(q).then((r) => { setResults(r); setOpen(true); }).catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);
  if (selected) {
    return (
      <div className="flex items-center justify-between rounded-xl bg-indigo-50 px-3.5 py-2.5 text-sm">
        <span><strong>{selected.name}</strong>
          {selected.city ? ` · ${selected.city}${selected.state ? `, ${selected.state}` : ''}` : ''}</span>
        <button type="button" className="font-semibold text-indigo-700"
          onClick={() => { onSelect(null); setQ(''); }}>Change</button>
      </div>
    );
  }
  return (
    <div className="relative">
      <input className="input" placeholder="Start typing your college name…"
        aria-label="Search your college" value={q}
        onChange={(e) => setQ(e.target.value)} onFocus={() => results.length && setOpen(true)} />
      {open && results.length > 0 && (
        <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-xl border border-slate-200 bg-white shadow-lg">
          {results.map((c) => (
            <li key={c.id}>
              <button type="button" className="w-full px-3.5 py-2.5 text-left text-sm hover:bg-slate-50"
                onClick={() => { onSelect(c); setOpen(false); }}>
                <span className="font-medium">{c.name}</span>
                <span className="block text-xs text-slate-500">
                  {[c.university, c.city, c.state, c.country].filter(Boolean).join(' · ') || c.code}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {q.trim().length >= 2 && open && results.length === 0 && (
        <p className="mt-1 text-xs text-slate-500">
          No matching college yet — you can request it from the Colleges page after signing up.
        </p>
      )}
    </div>
  );
}

export function CollegesPage() {
  const [q, setQ] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [form, setForm] = useState({ name: '', city: '', state: '', country: 'India', university: '', website_url: '' });
  const queryClient = useQueryClient();
  const { data: colleges, isLoading } = useQuery({
    queryKey: ['colleges', q], queryFn: () => eco.colleges(q),
  });
  const { data: mine } = useQuery({ queryKey: ['college-requests'], queryFn: eco.myCollegeRequests });
  const select = useMutation({
    mutationFn: (id: string) => eco.selectCollege(id),
    onSuccess: () => {
      setNotice('College selected. Your affiliation is unverified until your college approves it or you enter a join code.');
      queryClient.invalidateQueries({ queryKey: ['my-profile'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not select college'),
  });
  const request = useMutation({
    mutationFn: () => eco.requestCollege(Object.fromEntries(
      Object.entries(form).filter(([, v]) => v.trim())) as Record<string, string>),
    onSuccess: () => {
      setNotice('College requested. A platform admin will review it; you will be notified.');
      setForm({ name: '', city: '', state: '', country: 'India', university: '', website_url: '' });
      queryClient.invalidateQueries({ queryKey: ['college-requests'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Request failed'),
  });
  return (
    <div className="space-y-6">
      <PageHeader title="Colleges"
        subtitle="Find your college, explore its student community, or request a missing college. Selecting a college does not verify your affiliation." />
      {notice && <Notice>{notice}</Notice>}
      <input className="input max-w-xl" placeholder="Search by college, university or city…"
        aria-label="Search colleges" value={q} onChange={(e) => setQ(e.target.value)} />
      {isLoading ? <p className="text-slate-500">Loading colleges…</p>
        : !colleges?.length ? (
          <EmptyState title="No colleges found">
            Try another search, or request your college below — the directory grows through reviewed requests.
          </EmptyState>
        ) : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {colleges.map((c) => (
              <article key={c.id} className="card space-y-2">
                <h2 className="font-semibold">{c.name}</h2>
                <p className="text-sm text-slate-500">
                  {[c.university, c.city, c.state, c.country].filter(Boolean).join(' · ') || 'Location not listed'}
                </p>
                <p className="text-xs text-slate-400">{c.student_count} student{c.student_count === 1 ? '' : 's'} linked</p>
                <div className="flex gap-2 pt-1">
                  <Link className="btn-secondary !py-1.5" to={`/colleges/${c.id}`}>View college</Link>
                  <button type="button" className="btn-primary !py-1.5" disabled={select.isPending}
                    onClick={() => select.mutate(c.id)}>This is my college</button>
                </div>
              </article>
            ))}
          </section>
        )}
      <section className="card max-w-2xl space-y-3">
        <h2 className="font-semibold">Can't find your college?</h2>
        <p className="text-sm text-slate-500">Request it here. A platform admin reviews every request before it appears in the directory.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          {([['name', 'College name *'], ['university', 'University affiliation'], ['city', 'City'],
            ['state', 'State'], ['country', 'Country'], ['website_url', 'College website']] as const).map(([k, label]) => (
            <label key={k} className="text-sm">{label}
              <input className="input mt-1" value={form[k]}
                onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            </label>
          ))}
        </div>
        <button type="button" className="btn-primary" disabled={form.name.trim().length < 3 || request.isPending}
          onClick={() => request.mutate()}>Request college</button>
        {mine && mine.length > 0 && (
          <ul className="text-sm text-slate-600">
            {mine.map((r) => <li key={r.id}>{r.name} — <strong>{r.status}</strong></li>)}
          </ul>
        )}
      </section>
    </div>
  );
}

export function CollegeDetailPage() {
  const { collegeId = '' } = useParams();
  const { data: college, isLoading, error } = useQuery({
    queryKey: ['college', collegeId], queryFn: () => eco.college(collegeId),
  });
  if (isLoading) return <p className="text-slate-500">Loading college…</p>;
  if (error || !college) return <p role="alert" className="card text-red-700">College not found.</p>;
  return (
    <div className="space-y-6">
      <PageHeader title={college.name}
        subtitle={[college.university, college.city, college.state, college.country].filter(Boolean).join(' · ')} />
      <section className="card max-w-3xl space-y-3">
        {college.description && <p className="text-sm text-slate-600">{college.description}</p>}
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-slate-400">Type</dt><dd>{college.institution_type ?? 'Not listed'}</dd></div>
          <div><dt className="text-slate-400">Students linked</dt><dd>{college.student_count}</dd></div>
          {college.website_url && (
            <div><dt className="text-slate-400">Website</dt>
              <dd><a className="font-medium text-indigo-600" href={college.website_url}
                target="_blank" rel="noreferrer">{college.website_url}</a></dd></div>
          )}
        </dl>
        <div className="flex flex-wrap gap-2">
          <Link className="btn-secondary" to={`/discover?college=${college.id}`}>Students from this college</Link>
          <Link className="btn-secondary" to="/communities">College communities</Link>
          <Link className="btn-secondary" to="/events">Events</Link>
        </div>
      </section>
    </div>
  );
}

import { useSearchParams } from 'react-router-dom';
import { discover, type PublicStudent } from '../api/ecosystem';
import { profileService } from '../api/services';
import type { StudentProfile } from '../types';

export function StudentCard({ s }: { s: PublicStudent }) {
  return (
    <article className="card space-y-2">
      <div className="flex items-center gap-3">
        <span aria-hidden="true" className="flex h-11 w-11 items-center justify-center rounded-full bg-indigo-100 font-bold text-indigo-700">
          {s.name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()}
        </span>
        <div className="min-w-0">
          <Link to={`/students/${s.user_id}/public`} className="font-semibold hover:text-indigo-700">{s.name}</Link>
          <p className="truncate text-xs text-slate-500">{s.headline ?? s.target_roles[0] ?? 'Student'}</p>
        </div>
      </div>
      <p className="text-sm text-slate-500">
        {[s.college, s.department, s.graduation_year ? `Class of ${s.graduation_year}` : null]
          .filter(Boolean).join(' · ') || 'College not listed'}
        {s.affiliation_status === 'verified' ? ' ✓ verified' : ''}
      </p>
      {s.shared && s.shared.length > 0 && (
        <p className="text-xs text-teal-700">{s.shared.join(' · ')}</p>
      )}
      <div className="flex flex-wrap gap-1.5">
        {s.skills.slice(0, 5).map((sk) => (
          <span key={sk.name} className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            sk.evidence === 'ASSESSMENT_VERIFIED' ? 'bg-teal-50 text-teal-800' : 'bg-slate-100 text-slate-600'}`}>
            {sk.name}{sk.evidence === 'ASSESSMENT_VERIFIED' ? ' ✓' : ''}
          </span>
        ))}
      </div>
      {s.availability && <p className="text-xs text-slate-400">{s.availability}</p>}
    </article>
  );
}

export function DiscoverPage() {
  const [params] = useSearchParams();
  const [q, setQ] = useState('');
  const [skill, setSkill] = useState('');
  const [city, setCity] = useState('');
  const [year, setYear] = useState('');
  const college = params.get('college') ?? undefined;
  const { data, isLoading } = useQuery({
    queryKey: ['discover', q, skill, city, year, college],
    queryFn: () => discover.students({
      q, skill, city, college_id: college,
      graduation_year: year ? Number(year) : undefined, limit: 30,
    }),
  });
  const { data: recommended } = useQuery({ queryKey: ['recommended'], queryFn: discover.recommended });
  return (
    <div className="space-y-6">
      <PageHeader title="Discover Students"
        subtitle="Find students across colleges by name, skill, city or graduation year. ✓ marks assessment-verified skills." />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <input className="input" placeholder="Search by name" aria-label="Search by name" value={q} onChange={(e) => setQ(e.target.value)} />
        <input className="input" placeholder="Skill (e.g. Python)" aria-label="Filter by skill" value={skill} onChange={(e) => setSkill(e.target.value)} />
        <input className="input" placeholder="City" aria-label="Filter by city" value={city} onChange={(e) => setCity(e.target.value)} />
        <input className="input" placeholder="Graduation year" aria-label="Filter by graduation year" inputMode="numeric" value={year} onChange={(e) => setYear(e.target.value)} />
      </div>
      {recommended && recommended.length > 0 && !q && !skill && (
        <section className="space-y-3">
          <h2 className="font-semibold">Recommended for you</h2>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {recommended.slice(0, 6).map((s) => <StudentCard key={s.user_id} s={s} />)}
          </div>
        </section>
      )}
      {isLoading ? <p className="text-slate-500">Finding students…</p>
        : !data?.items.length ? (
          <EmptyState title="No students match yet">
            Try broader filters. Students appear here when their profile is public.
          </EmptyState>
        ) : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.items.map((s) => <StudentCard key={s.user_id} s={s} />)}
          </section>
        )}
    </div>
  );
}

export function PublicProfilePage() {
  const { userId = '' } = useParams();
  const { data: s, isLoading, error } = useQuery({
    queryKey: ['public-profile', userId], queryFn: () => discover.publicProfile(userId),
  });
  if (isLoading) return <p className="text-slate-500">Loading profile…</p>;
  if (error || !s) return <p role="alert" className="card text-red-700">This profile is private or unavailable.</p>;
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title={s.name} subtitle={s.headline ?? undefined} />
      <section className="card space-y-3">
        <p className="text-sm text-slate-600">
          {[s.college, s.department, s.degree, s.graduation_year ? `Class of ${s.graduation_year}` : null]
            .filter(Boolean).join(' · ')}
          {s.affiliation_status ? ` · Affiliation: ${s.affiliation_status}` : ''}
        </p>
        {s.bio && <p className="text-sm text-slate-600">{s.bio}</p>}
        {s.target_roles.length > 0 && <p className="text-sm"><strong>Target roles:</strong> {s.target_roles.join(', ')}</p>}
        {s.learning_interests.length > 0 && <p className="text-sm"><strong>Learning:</strong> {s.learning_interests.join(', ')}</p>}
        {s.availability && <p className="text-sm"><strong>Availability:</strong> {s.availability}</p>}
        <div className="flex flex-wrap gap-1.5">
          {s.skills.map((sk) => (
            <span key={sk.name} title={sk.evidence} className={`rounded-full px-2.5 py-1 text-xs font-medium ${
              sk.evidence === 'ASSESSMENT_VERIFIED' ? 'bg-teal-50 text-teal-800' : 'bg-slate-100 text-slate-600'}`}>
              {sk.name} · {sk.evidence.replaceAll('_', ' ').toLowerCase()}
            </span>
          ))}
        </div>
        {s.projects.length > 0 && (
          <div className="text-sm"><strong>Projects</strong>
            <ul className="mt-1 list-disc pl-5 text-slate-600">
              {s.projects.map((p) => <li key={p.title}>{p.title} ({p.status.replace('_', ' ')})</li>)}
            </ul></div>
        )}
        {s.achievements.length > 0 && <p className="text-sm"><strong>Achievements:</strong> {s.achievements.join('; ')}</p>}
        {s.certifications.length > 0 && <p className="text-sm"><strong>Certifications:</strong> {s.certifications.join('; ')}</p>}
        <div className="flex flex-wrap gap-3 text-sm font-medium text-indigo-600">
          {s.github_url && <a href={s.github_url} target="_blank" rel="noreferrer">GitHub</a>}
          {s.linkedin_url && <a href={s.linkedin_url} target="_blank" rel="noreferrer">LinkedIn</a>}
          {s.portfolio_url && <a href={s.portfolio_url} target="_blank" rel="noreferrer">Portfolio</a>}
        </div>
        <ConnectionActions s={s} />
      </section>
    </div>
  );
}

export function PublicProfileEditor({ profile }: { profile: StudentProfile }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    display_name: profile.display_name ?? '', headline: profile.headline ?? '',
    learning_interests: (profile.learning_interests ?? []).join(', '),
    achievements: (profile.achievements ?? []).join(', '),
    certifications: (profile.certifications ?? []).join(', '),
    availability: profile.availability ?? '', is_public: profile.is_public,
  });
  const [notice, setNotice] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: () => profileService.update({
      display_name: form.display_name || null, headline: form.headline || null,
      learning_interests: form.learning_interests.split(',').map((x) => x.trim()).filter(Boolean),
      achievements: form.achievements.split(',').map((x) => x.trim()).filter(Boolean),
      certifications: form.certifications.split(',').map((x) => x.trim()).filter(Boolean),
      availability: form.availability || null, is_public: form.is_public,
    }),
    onSuccess: () => { setNotice('Public profile saved.'); queryClient.invalidateQueries({ queryKey: ['my-profile'] }); },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not save'),
  });
  const field = (label: string, key: keyof typeof form, placeholder = '') => (
    <label className="text-sm">{label}
      <input className="input mt-1" placeholder={placeholder} value={String(form[key])}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );
  return (
    <section className="card space-y-4">
      <h2 className="font-semibold">Public student profile</h2>
      <p className="text-sm text-slate-500">
        Shown to students from other colleges when public. Email, phone and assessment
        scores are never shown. Verified skills come only from assessments.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {field('Display name', 'display_name')}
        {field('Headline', 'headline', 'Aspiring backend developer')}
        {field('Learning interests (comma separated)', 'learning_interests', 'DSA, Machine Learning')}
        {field('Availability', 'availability', 'Open to project collaboration')}
        {field('Achievements (comma separated)', 'achievements')}
        {field('Certifications (comma separated)', 'certifications')}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.is_public}
          onChange={(e) => setForm({ ...form, is_public: e.target.checked })} />
        Make my profile discoverable by students from other colleges
      </label>
      {notice && <Notice>{notice}</Notice>}
      <button type="button" className="btn-primary" disabled={save.isPending}
        onClick={() => save.mutate()}>Save public profile</button>
    </section>
  );
}

// Replaced with full connection actions in Phase 3.
function ConnectionActions(_props: { s: PublicStudent }) { return null; }
