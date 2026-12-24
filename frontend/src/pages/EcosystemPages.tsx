import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { eco, type College } from '../api/ecosystem';
import { EmptyState, Notice, PageHeader } from '../components/ui';
import { profileService } from '../api/services';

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
  const { data: profile } = useQuery({ queryKey: ['my-profile'], queryFn: profileService.mine });
  const verify = useMutation({
    mutationFn: () => eco.requestVerification(),
    onSuccess: () => {
      setNotice('Verification requested. Your college staff will review it; you will be notified.');
      queryClient.invalidateQueries({ queryKey: ['my-profile'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not request verification'),
  });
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
      {profile?.institution_name && (
        <section className="card flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm">
            Your college: <strong>{profile.institution_name}</strong>
            <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">
              {profile.affiliation_status ?? 'selected'}
            </span>
            {profile.affiliation_status !== 'verified' && (
              <span className="block text-slate-500">
                Selecting a college does not verify your affiliation. Request verification
                or enter your college join code.
              </span>
            )}
          </p>
          {profile.affiliation_status === 'selected' && (
            <button type="button" className="btn-primary !py-1.5" disabled={verify.isPending}
              onClick={() => verify.mutate()}>Request verification</button>
          )}
          {profile.affiliation_status === 'pending' && (
            <span className="text-sm text-slate-500">Verification pending review by your college.</span>
          )}
        </section>
      )}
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
        <p className="text-sm text-slate-500">
          Request it here. Requests are reviewed by the SkillBridge AI Platform
          Administration team before the college appears in the directory.
          Submitting a request does not verify your college affiliation.
        </p>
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
          <div>
            <h3 className="text-sm font-semibold">Your college requests</h3>
            <ul className="mt-2 space-y-2 text-sm text-slate-600">
              {mine.map((r) => (
                <li key={r.id} className="rounded-xl bg-slate-50 px-3 py-2">
                  <strong>{r.name}</strong>
                  <span className="ml-2 rounded-full bg-white px-2 py-0.5 text-xs font-semibold capitalize">
                    {r.status === 'pending' ? 'Pending review' : r.status}
                  </span>
                  <span className="block text-xs text-slate-500">
                    Submitted {new Date(r.created_at).toLocaleDateString()}
                    {r.status === 'pending' && ' · reviewed by the Platform Administration team'}
                    {r.reviewed_at && ` · reviewed ${new Date(r.reviewed_at).toLocaleDateString()}`}
                  </span>
                  {r.decision_reason && (
                    <span className="block">Reason: {r.decision_reason}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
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
  const { data: teammates } = useQuery({ queryKey: ['teammates'], queryFn: () => discover.teammates() });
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
      {(teammates?.teammates?.length ?? 0) > 0 && !q && (
        <section className="card space-y-2" aria-label="Complementary teammates">
          <h2 className="font-semibold">Complementary teammates for you</h2>
          <p className="text-xs text-slate-500">Engine: local-deterministic-nlp · verified strengths matched to your gaps; blocks and private profiles excluded.</p>
          <ul className="space-y-2 text-sm">
            {(teammates?.teammates ?? []).map((t: any) => (
              <li key={t.user_id}><strong>{t.name}</strong>{t.college ? ` · ${t.college}` : ''} — {t.reasons.join(' ')}</li>
            ))}
          </ul>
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

import { network } from '../api/ecosystem';

export function ConnectionActions({ s }: { s: PublicStudent }) {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['public-profile', s.user_id] });
    queryClient.invalidateQueries({ queryKey: ['connections'] });
    queryClient.invalidateQueries({ queryKey: ['discover'] });
  };
  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); setMsg(done); refresh(); }
    catch (e) { setMsg(e instanceof Error ? e.message : 'Action failed'); }
  };
  if (s.is_self) return null;
  return (
    <div className="space-y-2 pt-2">
      <div className="flex flex-wrap gap-2">
        {s.connection_status === 'accepted' ? (
          <>
            <Link className="btn-primary !py-1.5" to={`/messages/${s.user_id}`}>Message</Link>
            <button type="button" className="btn-secondary !py-1.5"
              onClick={() => act(() => network.removeConnection(s.connection_id!), 'Connection removed.')}>
              Remove connection</button>
          </>
        ) : s.connection_status === 'pending' && s.connection_direction === 'outgoing' ? (
          <button type="button" className="btn-secondary !py-1.5"
            onClick={() => act(() => network.removeConnection(s.connection_id!), 'Request cancelled.')}>
            Cancel request</button>
        ) : s.connection_status === 'pending' ? (
          <>
            <button type="button" className="btn-primary !py-1.5"
              onClick={() => act(() => network.respond(s.connection_id!, true), 'Connected!')}>Accept</button>
            <button type="button" className="btn-secondary !py-1.5"
              onClick={() => act(() => network.respond(s.connection_id!, false), 'Request rejected.')}>Reject</button>
          </>
        ) : (
          <button type="button" className="btn-primary !py-1.5"
            onClick={() => act(() => network.connect(s.user_id), 'Connection request sent.')}>Connect</button>
        )}
        <button type="button" className="btn-secondary !py-1.5"
          onClick={() => act(() => s.is_following ? network.unfollow(s.user_id) : network.follow(s.user_id),
            s.is_following ? 'Unfollowed.' : 'Following.')}>
          {s.is_following ? 'Unfollow' : 'Follow'}</button>
        <button type="button" className="btn-secondary !py-1.5"
          onClick={() => {
            const reason = window.prompt('Why are you reporting this student?');
            if (reason) act(() => network.report('user', s.user_id, reason), 'Report submitted for review.');
          }}>Report</button>
        <button type="button" className="btn-secondary !py-1.5 text-red-600"
          onClick={() => { if (window.confirm('Block this student? They will no longer see you.'))
            act(() => network.block(s.user_id), 'Student blocked.'); }}>Block</button>
      </div>
      {msg && <Notice>{msg}</Notice>}
    </div>
  );
}

export function ConnectionsPage() {
  const queryClient = useQueryClient();
  const [box, setBox] = useState('accepted');
  const [notice, setNotice] = useState<string | null>(null);
  const { data, isLoading } = useQuery({
    queryKey: ['connections', box], queryFn: () => network.connections(box),
    enabled: box !== 'blocked',
  });
  const { data: blocked, isLoading: blockedLoading } = useQuery({
    queryKey: ['blocks'], queryFn: network.blocks, enabled: box === 'blocked',
  });
  const act = async (fn: () => Promise<unknown>) => {
    await fn();
    queryClient.invalidateQueries({ queryKey: ['connections'] });
    queryClient.invalidateQueries({ queryKey: ['blocks'] });
  };
  return (
    <div className="space-y-6">
      <PageHeader title="My Network" subtitle="Connections, pending requests and people you follow across colleges." />
      {notice && <Notice>{notice}</Notice>}
      <div className="flex gap-2">
        {[['accepted', 'Connections'], ['incoming', 'Requests received'], ['outgoing', 'Requests sent'], ['blocked', 'Blocked']].map(([k, label]) => (
          <button key={k} type="button" onClick={() => setBox(k)}
            className={box === k ? 'btn-primary !py-1.5' : 'btn-secondary !py-1.5'}>{label}</button>
        ))}
      </div>
      {box === 'blocked' ? (
        blockedLoading ? <p className="text-slate-500">Loading…</p>
        : !blocked?.length ? (
          <EmptyState title="No blocked students">
            Students you block cannot see your profile or contact you. They will appear here so you can unblock them.
          </EmptyState>
        ) : (
          <ul className="max-w-2xl divide-y divide-slate-100 rounded-2xl border border-slate-200 bg-white px-4">
            {blocked.map((b) => (
              <li key={b.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <span>
                  <strong>{b.name}</strong>
                  <span className="block text-slate-500">
                    Blocked {new Date(b.blocked_at).toLocaleDateString()}
                  </span>
                </span>
                <button type="button" className="btn-secondary !py-1.5"
                  onClick={async () => {
                    await act(() => network.unblock(b.user_id));
                    setNotice(`${b.name} unblocked. They can see your public profile again; no connection was restored.`);
                  }}>
                  Unblock
                </button>
              </li>
            ))}
          </ul>
        )
      ) : isLoading ? <p className="text-slate-500">Loading…</p>
        : !data?.length ? <EmptyState title="Nothing here yet">Discover students and send your first connection request.</EmptyState>
        : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((c) => (
              <div key={c.connection_id} className="space-y-2">
                <StudentCard s={c.student} />
                {box === 'incoming' && (
                  <div className="flex gap-2">
                    <button type="button" className="btn-primary !py-1.5"
                      onClick={() => act(() => network.respond(c.connection_id, true))}>Accept</button>
                    <button type="button" className="btn-secondary !py-1.5"
                      onClick={() => act(() => network.respond(c.connection_id, false))}>Reject</button>
                  </div>
                )}
                {box !== 'incoming' && (
                  <button type="button" className="btn-secondary !py-1.5"
                    onClick={() => act(() => network.removeConnection(c.connection_id))}>
                    {box === 'outgoing' ? 'Cancel request' : 'Remove connection'}</button>
                )}
              </div>
            ))}
          </section>
        )}
    </div>
  );
}

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ['notifications'], queryFn: network.notifications });
  const { data: prefs } = useQuery({ queryKey: ['notif-prefs'], queryFn: network.prefs });
  const kinds = ['connection_request', 'connection_accepted', 'project_application',
    'community', 'study_group', 'event_reminder', 'message'];
  const toggle = async (kind: string) => {
    const muted = prefs?.muted_kinds ?? [];
    await network.setPrefs(muted.includes(kind) ? muted.filter((k) => k !== kind) : [...muted, kind]);
    queryClient.invalidateQueries({ queryKey: ['notif-prefs'] });
  };
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="Notifications" subtitle={data ? `${data.unread} unread` : undefined}
        action={<button type="button" className="btn-secondary" onClick={async () => {
          await network.readAll(); queryClient.invalidateQueries({ queryKey: ['notifications'] });
        }}>Mark all read</button>} />
      {isLoading ? <p className="text-slate-500">Loading…</p>
        : !data?.items.length ? <EmptyState title="No notifications yet">Connection requests, community replies and announcements will appear here.</EmptyState>
        : (
          <ul className="space-y-2">
            {data.items.map((n) => (
              <li key={n.id} className={`card !py-3 ${n.is_read ? 'opacity-70' : ''}`}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{n.title}</p>
                    {n.body && <p className="text-sm text-slate-500">{n.body}</p>}
                    <p className="text-xs text-slate-400">{new Date(n.created_at).toLocaleString()}</p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    {n.link && <Link className="text-sm font-semibold text-indigo-600" to={n.link}>Open</Link>}
                    {!n.is_read && (
                      <button type="button" className="text-sm text-slate-500" onClick={async () => {
                        await network.readOne(n.id);
                        queryClient.invalidateQueries({ queryKey: ['notifications'] });
                      }}>Mark read</button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      <section className="card space-y-2">
        <h2 className="font-semibold">Preferences</h2>
        <p className="text-sm text-slate-500">Mute notification types you don't want.</p>
        {kinds.map((k) => (
          <label key={k} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={!(prefs?.muted_kinds ?? []).includes(k)}
              onChange={() => toggle(k)} />
            {k.replaceAll('_', ' ')}
          </label>
        ))}
      </section>
    </div>
  );
}

import { collab, type CollabProject } from '../api/ecosystem';

function ProjectCard({ p }: { p: CollabProject }) {
  return (
    <article className="card space-y-2">
      <Link to={`/collab-projects/${p.id}`} className="font-semibold hover:text-indigo-700">{p.title}</Link>
      <p className="line-clamp-3 text-sm text-slate-500">{p.description}</p>
      <p className="text-xs text-slate-400">
        {p.owner ? `by ${p.owner.name}${p.owner.college ? ` · ${p.owner.college}` : ''} · ` : ''}
        {p.member_count} member{p.member_count === 1 ? '' : 's'} · {p.positions} open position{p.positions === 1 ? '' : 's'} · {p.difficulty}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {p.technologies.map((t) => (
          <span key={t} className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">{t}</span>
        ))}
        {p.roles_needed.map((r) => (
          <span key={r} className="rounded-full bg-teal-50 px-2 py-0.5 text-xs font-medium text-teal-800">Needs: {r}</span>
        ))}
      </div>
    </article>
  );
}

export function CollabProjectsPage() {
  const [q, setQ] = useState('');
  const [tech, setTech] = useState('');
  const [mine, setMine] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    title: '', description: '', technologies: '', required_skills: '',
    roles_needed: '', positions: '2', difficulty: 'intermediate', duration_weeks: '6',
  });
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['collab', q, tech, mine],
    queryFn: () => collab.list({ q, technology: tech, mine: mine ? 'true' : undefined, status: mine ? 'all' : 'open' }),
  });
  const create = useMutation({
    mutationFn: () => collab.create({
      title: form.title, description: form.description,
      technologies: form.technologies.split(',').map((x) => x.trim()).filter(Boolean),
      required_skills: form.required_skills.split(',').map((x) => x.trim()).filter(Boolean),
      roles_needed: form.roles_needed.split(',').map((x) => x.trim()).filter(Boolean),
      positions: Number(form.positions) || 1, difficulty: form.difficulty,
      duration_weeks: Number(form.duration_weeks) || null,
    }),
    onSuccess: () => {
      setNotice('Project published. Students from any college can now apply.');
      setShowForm(false);
      queryClient.invalidateQueries({ queryKey: ['collab'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not publish'),
  });
  const f = (label: string, key: keyof typeof form, ph = '') => (
    <label className="text-sm">{label}
      <input className="input mt-1" placeholder={ph} value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );
  return (
    <div className="space-y-6">
      <PageHeader title="Project Collaboration"
        subtitle="Find teammates from any college, or publish your project idea and recruit your team."
        action={<button type="button" className="btn-primary" onClick={() => setShowForm(!showForm)}>
          {showForm ? 'Close' : 'Publish a project'}</button>} />
      {notice && <Notice>{notice}</Notice>}
      {showForm && (
        <section className="card max-w-3xl space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            {f('Project title *', 'title', 'AI-powered career assistant')}
            {f('Technologies (comma separated)', 'technologies', 'React, Python, PostgreSQL')}
            {f('Roles needed (comma separated)', 'roles_needed', 'React developer, ML engineer')}
            {f('Required skills (comma separated)', 'required_skills', 'Python, React')}
            {f('Open positions', 'positions')}
            {f('Duration (weeks)', 'duration_weeks')}
            <label className="text-sm">Difficulty
              <select className="input mt-1" value={form.difficulty}
                onChange={(e) => setForm({ ...form, difficulty: e.target.value })}>
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
            </label>
          </div>
          <label className="block text-sm">Description *
            <textarea className="input mt-1" rows={4} value={form.description}
              placeholder="What are you building, who is it for, and what will teammates do?"
              onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </label>
          <button type="button" className="btn-primary" disabled={create.isPending}
            onClick={() => create.mutate()}>Publish project</button>
        </section>
      )}
      <div className="flex flex-wrap gap-3">
        <input className="input max-w-xs" placeholder="Search projects" aria-label="Search projects"
          value={q} onChange={(e) => setQ(e.target.value)} />
        <input className="input max-w-xs" placeholder="Technology (e.g. React)" aria-label="Filter by technology"
          value={tech} onChange={(e) => setTech(e.target.value)} />
        <button type="button" className={mine ? 'btn-primary' : 'btn-secondary'}
          onClick={() => setMine(!mine)}>My projects</button>
      </div>
      {isLoading ? <p className="text-slate-500">Loading projects…</p>
        : isError ? (
          <div role="alert" className="card space-y-3 text-red-700">
            <p>Could not load projects{error instanceof Error ? `: ${error.message}` : ''}. This is a loading error, not an empty listing.</p>
            <button type="button" className="btn-secondary" onClick={() => refetch()}>Retry</button>
          </div>
        )
        : !data?.length ? <EmptyState title="No projects found">Publish the first project idea and recruit teammates from other colleges.</EmptyState>
        : <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((p) => <ProjectCard key={p.id} p={p} />)}
          </section>}
    </div>
  );
}

export function CollabProjectDetailPage() {
  const { projectId = '' } = useParams();
  const queryClient = useQueryClient();
  const [role, setRole] = useState('');
  const [message, setMessage] = useState('');
  const [taskTitle, setTaskTitle] = useState('');
  const [updateBody, setUpdateBody] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const { data: p, isLoading, error } = useQuery({
    queryKey: ['collab', projectId], queryFn: () => collab.get(projectId),
  });
  const { data: applications } = useQuery({
    queryKey: ['collab-apps', projectId], queryFn: () => collab.applications(projectId),
    enabled: !!p?.is_owner,
  });
  const { data: teamRecs, isLoading: teamLoading, isError: teamError } = useQuery({
    queryKey: ['collab-team-recs', projectId], queryFn: () => collab.teamRecommendations(projectId),
    enabled: !!p?.is_owner,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['collab', projectId] });
    queryClient.invalidateQueries({ queryKey: ['collab-apps', projectId] });
  };
  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); setNotice(done); refresh(); }
    catch (e) { setNotice(e instanceof Error ? e.message : 'Action failed'); }
  };
  if (isLoading) return <p className="text-slate-500">Loading project…</p>;
  if (error || !p) return <p role="alert" className="card text-red-700">Project not found.</p>;
  return (
    <div className="max-w-4xl space-y-6">
      <PageHeader title={p.title}
        subtitle={`${p.status.replace('_', ' ')} · ${p.difficulty}${p.duration_weeks ? ` · ${p.duration_weeks} weeks` : ''}${p.owner ? ` · by ${p.owner.name}` : ''}`} />
      {notice && <Notice>{notice}</Notice>}
      <section className="card space-y-3">
        <p className="text-sm text-slate-600">{p.description}</p>
        <p className="text-sm"><strong>Technologies:</strong> {p.technologies.join(', ') || '—'}</p>
        <p className="text-sm"><strong>Roles needed:</strong> {p.roles_needed.join(', ') || '—'} ({p.positions} positions)</p>
        {p.github_url && <a className="text-sm font-medium text-indigo-600" href={p.github_url} target="_blank" rel="noreferrer">GitHub repository</a>}
        {p.is_owner && p.status !== 'completed' && (
          <div className="flex gap-2">
            <button type="button" className="btn-secondary !py-1.5"
              onClick={() => act(() => collab.patch(p.id, { status: 'in_progress' }), 'Project started.')}>Start project</button>
            <button type="button" className="btn-primary !py-1.5"
              onClick={() => act(() => collab.patch(p.id, { status: 'completed' }),
                'Project completed. Project-evidenced skills recorded for members.')}>Mark completed</button>
          </div>
        )}
      </section>
      <section className="card space-y-3">
        <h2 className="font-semibold">Team ({p.member_count})</h2>
        <ul className="space-y-1 text-sm">
          {p.members?.map((m) => (
            <li key={m.user_id}>
              {m.student ? <Link className="font-medium text-indigo-600" to={`/students/${m.user_id}/public`}>{m.student.name}</Link> : 'Student'}
              {' — '}{m.role}{m.student?.college ? ` · ${m.student.college}` : ''}
            </li>
          ))}
        </ul>
      </section>
      {!p.is_member && p.status === 'open' && (
        <section className="card space-y-3">
          <h2 className="font-semibold">Apply to join</h2>
          {p.my_application?.status === 'pending' ? (
            <>
              <p className="text-sm text-slate-500">Your application as {p.my_application.role} is pending.</p>
              <button type="button" className="btn-secondary"
                onClick={() => act(() => collab.withdraw(p.id), 'Application withdrawn.')}>Withdraw application</button>
            </>
          ) : (
            <>
              <input className="input" placeholder="Role you want (e.g. React developer)"
                aria-label="Role you want" value={role} onChange={(e) => setRole(e.target.value)} />
              <textarea className="input" rows={3} placeholder="Why are you a good fit? Links to your work help."
                aria-label="Application message" value={message} onChange={(e) => setMessage(e.target.value)} />
              <button type="button" className="btn-primary" disabled={role.trim().length < 2}
                onClick={() => act(() => collab.apply(p.id, role, message), 'Application sent.')}>Apply</button>
            </>
          )}
        </section>
      )}
      {p.is_owner && (
        <section className="card space-y-3" aria-label="Recommended teammates">
          <h2 className="font-semibold">Recommended teammates</h2>
          <p className="text-xs text-slate-500">Complementary verified skills for this project · engine: local-deterministic-nlp · public profiles only, blocks respected.</p>
          {teamLoading && <p className="text-sm text-slate-500">Finding complementary teammates…</p>}
          {teamError && <p className="text-sm text-red-600" role="alert">Team recommendations unavailable right now.</p>}
          {teamRecs && !(teamRecs.teammates ?? []).length && (
            <p className="text-sm text-slate-500">No complementary public profiles found yet.</p>)}
          {(teamRecs?.teammates ?? []).map((t: any) => (
            <div key={t.user_id} className="border-b border-slate-100 pb-2 text-sm">
              <Link className="font-medium text-indigo-600" to={`/students/${t.user_id}/public`}>{t.name}</Link>
              {t.college ? ` · ${t.college}` : ''}
              {(t.reasons ?? []).map((r: string) => <p key={r} className="text-slate-500">{r}</p>)}
            </div>
          ))}
        </section>
      )}
      {p.is_owner && applications && (
        <section className="card space-y-3">
          <h2 className="font-semibold">Applications</h2>
          {!applications.length ? <p className="text-sm text-slate-500">No applications yet.</p>
            : applications.map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
                <div className="text-sm">
                  <strong>{a.student?.name ?? 'Student'}</strong> — {a.role} · {a.status}
                  {a.message && <p className="text-slate-500">{a.message}</p>}
                </div>
                {a.status === 'pending' && (
                  <div className="flex gap-2">
                    <button type="button" className="btn-primary !py-1.5"
                      onClick={() => act(() => collab.respond(p.id, a.id, true), 'Applicant accepted.')}>Accept</button>
                    <button type="button" className="btn-secondary !py-1.5"
                      onClick={() => act(() => collab.respond(p.id, a.id, false), 'Applicant rejected.')}>Reject</button>
                  </div>
                )}
              </div>
            ))}
        </section>
      )}
      {p.is_member && (
        <>
          <section className="card space-y-3">
            <h2 className="font-semibold">Tasks</h2>
            <ul className="space-y-2 text-sm">
              {p.tasks?.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3">
                  <span className={t.status === 'done' ? 'line-through text-slate-400' : ''}>{t.title}</span>
                  <select className="input !w-auto !py-1" value={t.status} aria-label={`Status of ${t.title}`}
                    onChange={(e) => act(() => collab.setTask(p.id, t.id, e.target.value), 'Task updated.')}>
                    <option value="todo">To do</option>
                    <option value="in_progress">In progress</option>
                    <option value="done">Done</option>
                  </select>
                </li>
              ))}
            </ul>
            <div className="flex gap-2">
              <input className="input" placeholder="New task" aria-label="New task"
                value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
              <button type="button" className="btn-primary" disabled={taskTitle.trim().length < 3}
                onClick={() => act(async () => { await collab.addTask(p.id, taskTitle); setTaskTitle(''); }, 'Task added.')}>Add</button>
            </div>
          </section>
          <section className="card space-y-3">
            <h2 className="font-semibold">Progress updates</h2>
            {p.updates?.map((u) => (
              <div key={u.id} className="text-sm">
                <strong>{u.author_name}</strong> <span className="text-slate-400">{new Date(u.created_at).toLocaleString()}</span>
                <p className="text-slate-600">{u.body}</p>
              </div>
            ))}
            <textarea className="input" rows={2} placeholder="Share progress with your team…"
              aria-label="Progress update" value={updateBody} onChange={(e) => setUpdateBody(e.target.value)} />
            <button type="button" className="btn-primary" disabled={updateBody.trim().length < 2}
              onClick={() => act(async () => { await collab.addUpdate(p.id, updateBody); setUpdateBody(''); }, 'Update posted.')}>Post update</button>
          </section>
        </>
      )}
    </div>
  );
}

import { communities, type Community, type CommunityPost } from '../api/ecosystem';

export function CommunitiesPage() {
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ name: '', description: '', topic: 'general' });
  const [notice, setNotice] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ['communities', q], queryFn: () => communities.list(q) });
  const { data: intel, isLoading: intelLoading, isError: intelError } = useQuery({ queryKey: ['community-intelligence'], queryFn: communities.intelligence });
  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); setNotice(done); queryClient.invalidateQueries({ queryKey: ['communities'] }); }
    catch (e) { setNotice(e instanceof Error ? e.message : 'Action failed'); }
  };
  return (
    <div className="space-y-6">
      <PageHeader title="Communities"
        subtitle="Topic and college communities with students from across India. Official communities are run by SkillBridge; others are student-created."
        action={<button type="button" className="btn-primary" onClick={() => setShowForm(!showForm)}>
          {showForm ? 'Close' : 'Create community'}</button>} />
      {notice && <Notice>{notice}</Notice>}
      {showForm && (
        <section className="card max-w-2xl space-y-3">
          <input className="input" placeholder="Community name" aria-label="Community name"
            value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <textarea className="input" rows={3} placeholder="What is this community for?"
            aria-label="Community description" value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <button type="button" className="btn-primary" disabled={form.name.trim().length < 3}
            onClick={() => act(async () => { await communities.create(form); setShowForm(false); }, 'Community created. You are its admin.')}>
            Create</button>
        </section>
      )}
      {intelLoading && <p className="text-sm text-slate-500">Loading recommendations for you…</p>}
      {intelError && <p className="text-sm text-red-600" role="alert">Recommendations unavailable right now.</p>}
      {intel && (
        <section className="card space-y-2" aria-label="Community intelligence">
          <h2 className="font-semibold">For you</h2>
          <p className="text-xs text-slate-500">Engine: local-deterministic-nlp · placement preparation indicator {intel.placement_preparation_indicator?.score_percent}% (not a job probability)</p>
          {(intel.unanswered_questions ?? []).slice(0, 3).map((post: any) => (
            <p key={post.id} className="text-sm">Unanswered: {post.title} {(post.suggested_tags ?? []).length ? `· tags: ${post.suggested_tags.join(', ')}` : ''}</p>
          ))}
          {(intel.relevant_communities ?? []).map((c: any) => (
            <p key={c.id} className="text-sm">Community: <strong>{c.name}</strong> — {c.reason}</p>
          ))}
          {(intel.upcoming_events ?? []).slice(0, 3).map((e: any) => (
            <p key={e.id} className="text-sm">Event: {e.title} ({e.verification_status})</p>
          ))}
          {(intel.knowledgeable_answerers ?? []).length > 0 && (
            <div>
              <h3 className="text-sm font-semibold">Students who may answer open questions</h3>
              {(intel.knowledgeable_answerers ?? []).map((a: any) => (
                <p key={a.user_id} className="text-sm">
                  <Link className="font-medium text-indigo-600" to={`/students/${a.user_id}/public`}>{a.name}</Link>
                  {' — '}{a.reason}</p>
              ))}
            </div>
          )}
          {(intel.project_opportunities ?? []).length > 0 && (
            <div>
              <h3 className="text-sm font-semibold">Project opportunities for you</h3>
              {(intel.project_opportunities ?? []).map((pr: any) => (
                <p key={pr.id} className="text-sm">
                  <Link className="font-medium text-indigo-600" to={`/collab-projects/${pr.id}`}>{pr.title}</Link>
                  {' — '}{pr.reason}
                  {(pr.you_can_contribute ?? []).length ? ` You can contribute: ${pr.you_can_contribute.join(', ')}.` : ''}
                  {(pr.gap_skills ?? []).length ? ` Practises your gaps: ${pr.gap_skills.join(', ')}.` : ''}</p>
              ))}
            </div>
          )}
          {!(intel.unanswered_questions ?? []).length && !(intel.relevant_communities ?? []).length
            && !(intel.knowledgeable_answerers ?? []).length && !(intel.project_opportunities ?? []).length && (
            <p className="text-sm text-slate-500">No personalised community recommendations yet — join a community or set your target role.</p>
          )}
        </section>
      )}
      <input className="input max-w-xl" placeholder="Search communities" aria-label="Search communities"
        value={q} onChange={(e) => setQ(e.target.value)} />
      {isLoading ? <p className="text-slate-500">Loading communities…</p>
        : !data?.length ? <EmptyState title="No communities found">Try a different search, or create the first community for your topic above.</EmptyState>
        : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((c: Community) => (
              <article key={c.id} className="card space-y-2">
                <Link to={`/communities/${c.id}`} className="font-semibold hover:text-indigo-700">{c.name}</Link>
                {c.is_official && <span className="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">Official</span>}
                <p className="line-clamp-2 text-sm text-slate-500">{c.description}</p>
                <p className="text-xs text-slate-400">{c.member_count} members · {c.post_count} posts</p>
                {c.is_member
                  ? <button type="button" className="btn-secondary !py-1.5"
                      onClick={() => act(() => communities.leave(c.id), 'Left community.')}>Leave</button>
                  : <button type="button" className="btn-primary !py-1.5"
                      onClick={() => act(() => communities.join(c.id), 'Joined community.')}>Join</button>}
              </article>
            ))}
          </section>
        )}
    </div>
  );
}

function PostCard({ p, canModerate = false }: { p: CommunityPost; canModerate?: boolean }) {
  const queryClient = useQueryClient();
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['community-posts'] });
    queryClient.invalidateQueries({ queryKey: ['bookmarks'] });
  };
  return (
    <article className="card space-y-2">
      <div className="flex items-start justify-between gap-3">
        <Link to={`/posts/${p.id}`} className="font-semibold hover:text-indigo-700">
          {p.kind === 'question' ? '❓ ' : ''}{p.title}</Link>
        <span className="shrink-0 text-xs text-slate-400">{new Date(p.created_at).toLocaleDateString()}</span>
      </div>
      <p className="line-clamp-3 text-sm text-slate-500">{p.body}</p>
      <p className="text-xs text-slate-400">
        by {p.author?.name ?? 'Student'}{p.author?.college ? ` · ${p.author.college}` : ''}
        {p.tags.length ? ` · ${p.tags.map((t) => `#${t}`).join(' ')}` : ''}
      </p>
      <div className="flex gap-2 text-sm">
        <button type="button" className={p.has_upvoted ? 'btn-primary !py-1' : 'btn-secondary !py-1'}
          onClick={async () => { await communities.upvote(p.id); refresh(); }}>▲ {p.upvotes}</button>
        <Link className="btn-secondary !py-1" to={`/posts/${p.id}`}>💬 {p.comment_count}</Link>
        <button type="button" className="btn-secondary !py-1"
          onClick={async () => { await communities.bookmark(p.id); refresh(); }}>
          {p.is_bookmarked ? 'Bookmarked' : 'Bookmark'}</button>
        {(canModerate || p.author?.is_self) && (
          <button type="button" className="btn-secondary !py-1 !text-red-600"
            onClick={async () => {
              if (window.confirm('Remove this post? It will no longer be visible.')) {
                await communities.removePost(p.id); refresh();
              }
            }}>
            Remove post</button>
        )}
      </div>
    </article>
  );
}

export function BookmarksPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['bookmarks'], queryFn: communities.bookmarks,
  });
  return (
    <div className="space-y-6">
      <PageHeader title="Saved Posts"
        subtitle="Community posts you bookmarked. Removing a bookmark here does not delete the post." />
      {isLoading ? <p className="text-slate-500">Loading saved posts…</p>
        : error ? <Notice tone="error">Could not load saved posts. Please refresh.</Notice>
        : !data?.length ? (
          <EmptyState title="No saved posts yet">
            Bookmark a post in any community and it will be listed here.
          </EmptyState>
        ) : (
          <section className="grid gap-4 lg:grid-cols-2">
            {data.map((p) => <PostCard key={p.id} p={p} />)}
          </section>
        )}
    </div>
  );
}

export function CommunityDetailPage() {
  const { communityId = '' } = useParams();
  const queryClient = useQueryClient();
  const [sort, setSort] = useState('recent');
  const [q, setQ] = useState('');
  const [form, setForm] = useState({ kind: 'post', title: '', body: '', tags: '' });
  const [notice, setNotice] = useState<string | null>(null);
  const [tagHelp, setTagHelp] = useState<any>(null);
  const [tagHelpState, setTagHelpState] = useState<'idle' | 'loading' | 'error'>('idle');
  const { data: c } = useQuery({ queryKey: ['community', communityId], queryFn: () => communities.get(communityId) });
  const { data: posts, isLoading } = useQuery({
    queryKey: ['community-posts', communityId, sort, q],
    queryFn: () => communities.posts(communityId, { sort, q }),
  });
  if (!c) return <p className="text-slate-500">Loading community…</p>;
  return (
    <div className="space-y-6">
      <PageHeader title={c.name} subtitle={`${c.description} · ${c.member_count} members`} />
      {notice && <Notice>{notice}</Notice>}
      {!c.is_member ? (
        <button type="button" className="btn-primary" onClick={async () => {
          await communities.join(c.id);
          queryClient.invalidateQueries({ queryKey: ['community', communityId] });
        }}>Join community to post</button>
      ) : (
        <section className="card max-w-3xl space-y-3">
          <div className="flex gap-2">
            {['post', 'question'].map((k) => (
              <button key={k} type="button" onClick={() => setForm({ ...form, kind: k })}
                className={form.kind === k ? 'btn-primary !py-1.5' : 'btn-secondary !py-1.5'}>
                {k === 'post' ? 'Post' : 'Ask a question'}</button>
            ))}
          </div>
          <input className="input" placeholder="Title" aria-label="Post title"
            value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <textarea className="input" rows={4} placeholder="Share details, code, or your question…"
            aria-label="Post body" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} />
          <input className="input" placeholder="Tags (comma separated)" aria-label="Tags"
            value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} />
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn-secondary !py-1.5"
              disabled={tagHelpState === 'loading' || form.title.trim().length < 3}
              onClick={async () => {
                setTagHelpState('loading');
                try { setTagHelp(await communities.suggestTags(form.title, form.body)); setTagHelpState('idle'); }
                catch { setTagHelpState('error'); }
              }}>
              {tagHelpState === 'loading' ? 'Suggesting…' : 'Suggest tags & check duplicates'}</button>
            <span className="text-xs text-slate-500">Engine: local-deterministic-nlp</span>
          </div>
          {tagHelpState === 'error' && <p className="text-sm text-red-600" role="alert">Tag suggestions unavailable right now.</p>}
          {tagHelp && (
            <div className="space-y-2 text-sm" aria-live="polite">
              {(tagHelp.suggested_tags ?? []).length ? (
                <p>Suggested tags:{' '}
                  {tagHelp.suggested_tags.map((t: string) => (
                    <button key={t} type="button"
                      className="mr-1 rounded-full border border-slate-300 px-2.5 py-0.5 text-xs hover:border-indigo-400"
                      onClick={() => setForm((f) => ({
                        ...f,
                        tags: [...new Set([...f.tags.split(',').map((x) => x.trim()).filter(Boolean), t])].join(', '),
                      }))}>+ {t}</button>
                  ))}</p>
              ) : <p className="text-slate-500">No tag suggestions for this text yet.</p>}
              {(tagHelp.possible_duplicates ?? []).length > 0 && (
                <div className="rounded-xl bg-amber-50 px-3 py-2 text-amber-800">
                  <p className="font-semibold">Possible duplicates — check before posting:</p>
                  <ul className="list-disc pl-5">
                    {tagHelp.possible_duplicates.map((d: any) => (
                      <li key={d.id}><Link className="underline" to={`/posts/${d.id}`}>{d.title}</Link>
                        {' '}({Math.round(d.similarity * 100)}% similar)</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
          <button type="button" className="btn-primary"
            disabled={form.title.trim().length < 4 || form.body.trim().length < 4}
            onClick={async () => {
              try {
                await communities.createPost(c.id, {
                  kind: form.kind, title: form.title, body: form.body,
                  tags: form.tags.split(',').map((x) => x.trim()).filter(Boolean),
                });
                setForm({ kind: 'post', title: '', body: '', tags: '' });
                setNotice('Posted.');
                queryClient.invalidateQueries({ queryKey: ['community-posts'] });
              } catch (e) { setNotice(e instanceof Error ? e.message : 'Could not post'); }
            }}>Publish</button>
        </section>
      )}
      <div className="flex flex-wrap gap-3">
        <input className="input max-w-xs" placeholder="Search discussions" aria-label="Search discussions"
          value={q} onChange={(e) => setQ(e.target.value)} />
        {[['recent', 'Recent'], ['trending', 'Trending']].map(([k, label]) => (
          <button key={k} type="button" onClick={() => setSort(k)}
            className={sort === k ? 'btn-primary' : 'btn-secondary'}>{label}</button>
        ))}
      </div>
      {isLoading ? <p className="text-slate-500">Loading discussions…</p>
        : !posts?.length ? <EmptyState title="No discussions yet">Start the first conversation above.</EmptyState>
        : (
          <section className="grid gap-4 lg:grid-cols-2">
            {posts.map((p) => (
              <PostCard key={p.id} p={p} canModerate={c.my_role === 'admin' || c.my_role === 'moderator'} />
            ))}
          </section>
        )}
    </div>
  );
}

export function PostDetailPage() {
  const { postId = '' } = useParams();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [body, setBody] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const { data: p, isLoading, error } = useQuery({
    queryKey: ['post', postId], queryFn: () => communities.post(postId),
  });
  const { data: community } = useQuery({
    queryKey: ['community', p?.community_id],
    queryFn: () => communities.get(p!.community_id),
    enabled: !!p?.community_id,
  });
  const canModerate = community?.my_role === 'admin' || community?.my_role === 'moderator';
  if (isLoading) return <p className="text-slate-500">Loading…</p>;
  if (error || !p) return <p role="alert" className="card text-red-700">Post not found.</p>;
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title={p.title}
        subtitle={`by ${p.author?.name ?? 'Student'}${p.author?.college ? ` · ${p.author.college}` : ''}`} />
      {notice && <Notice>{notice}</Notice>}
      <section className="card space-y-3">
        <p className="whitespace-pre-wrap text-sm text-slate-700">{p.body}</p>
        <div className="flex gap-2">
          <button type="button" className="btn-secondary !py-1.5" onClick={async () => {
            await communities.upvote(p.id);
            queryClient.invalidateQueries({ queryKey: ['post', postId] });
          }}>▲ {p.upvotes} Upvote</button>
          <button type="button" className="btn-secondary !py-1.5" onClick={() => {
            const reason = window.prompt('Why are you reporting this post?');
            if (reason) network.report('post', p.id, reason);
          }}>Report</button>
          {(canModerate || p.author?.is_self) && (
            <button type="button" className="btn-secondary !py-1.5 !text-red-600"
              onClick={async () => {
                if (!window.confirm('Remove this post? It will no longer be visible.')) return;
                try {
                  await communities.removePost(p.id);
                  queryClient.invalidateQueries({ queryKey: ['community-posts'] });
                  navigate(`/communities/${p.community_id}`);
                } catch (e) {
                  setNotice(e instanceof Error ? e.message : 'Could not remove post');
                }
              }}>
              Remove post</button>
          )}
        </div>
      </section>
      <section className="space-y-3">
        <h2 className="font-semibold">{p.kind === 'question' ? 'Answers & comments' : 'Comments'} ({p.comment_count})</h2>
        {p.comments?.map((c) => (
          <article key={c.id} className={`card !py-3 ${c.is_answer ? 'border-teal-200 bg-teal-50/50' : ''}`}>
            <p className="text-sm"><strong>{c.author?.name ?? 'Student'}</strong>
              {c.is_answer ? ' · Answer' : ''}</p>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{c.body}</p>
            {(canModerate || c.author?.is_self) && (
              <button type="button" className="mt-2 text-sm font-medium text-red-600"
                onClick={async () => {
                  if (!window.confirm('Delete this comment?')) return;
                  try {
                    await communities.removeComment(c.id);
                    queryClient.invalidateQueries({ queryKey: ['post', postId] });
                  } catch (e) {
                    setNotice(e instanceof Error ? e.message : 'Could not delete comment');
                  }
                }}>
                Delete comment</button>
            )}
          </article>
        ))}
        <div className="card space-y-3">
          <textarea className="input" rows={3} placeholder={p.kind === 'question' ? 'Write your answer…' : 'Write a comment…'}
            aria-label="Comment" value={body} onChange={(e) => setBody(e.target.value)} />
          <button type="button" className="btn-primary" disabled={body.trim().length < 2}
            onClick={async () => {
              await communities.comment(p.id, body, p.kind === 'question');
              setBody('');
              queryClient.invalidateQueries({ queryKey: ['post', postId] });
            }}>{p.kind === 'question' ? 'Post answer' : 'Comment'}</button>
        </div>
      </section>
    </div>
  );
}

import { studyGroups, type StudyGroup } from '../api/ecosystem';

export function StudyGroupsPage() {
  const [topic, setTopic] = useState('');
  const [partnerTopic, setPartnerTopic] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ name: '', topic: 'DSA', goal: '', weekly_target: '', description: '' });
  const { data, isLoading } = useQuery({
    queryKey: ['study-groups', topic], queryFn: () => studyGroups.list({ topic: topic || undefined }),
  });
  const { data: partners } = useQuery({
    queryKey: ['partners', partnerTopic], queryFn: () => studyGroups.partners(partnerTopic),
    enabled: partnerTopic.trim().length >= 2,
  });
  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); setNotice(done); queryClient.invalidateQueries({ queryKey: ['study-groups'] }); }
    catch (e) { setNotice(e instanceof Error ? e.message : 'Action failed'); }
  };
  return (
    <div className="space-y-6">
      <PageHeader title="Study Groups & Peer Learning"
        subtitle="Learn together: DSA partners, AI/ML circles, web dev groups, mock interviews and weekly targets."
        action={<button type="button" className="btn-primary" onClick={() => setShowForm(!showForm)}>
          {showForm ? 'Close' : 'Create study group'}</button>} />
      {notice && <Notice>{notice}</Notice>}
      {showForm && (
        <section className="card max-w-2xl space-y-3">
          {([['name', 'Group name *', 'DSA Daily Grind'], ['topic', 'Topic *', 'DSA'],
            ['goal', 'Group goal', '150 problems by placement season'],
            ['weekly_target', 'Weekly target', '25 problems / week']] as const).map(([k, label, ph]) => (
            <label key={k} className="block text-sm">{label}
              <input className="input mt-1" placeholder={ph} value={form[k]}
                onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            </label>
          ))}
          <textarea className="input" rows={3} placeholder="Description"
            aria-label="Description" value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <button type="button" className="btn-primary" disabled={form.name.trim().length < 3}
            onClick={() => act(async () => { await studyGroups.create(form); setShowForm(false); }, 'Study group created.')}>
            Create group</button>
        </section>
      )}
      <section className="card max-w-3xl space-y-3">
        <h2 className="font-semibold">Find a learning partner</h2>
        <div className="flex flex-wrap gap-2">
          {['DSA', 'Machine Learning', 'Web Development', 'Backend', 'Mock interviews'].map((t) => (
            <button key={t} type="button" className={partnerTopic === t ? 'btn-primary !py-1.5' : 'btn-secondary !py-1.5'}
              onClick={() => setPartnerTopic(t)}>{t}</button>
          ))}
        </div>
        {partnerTopic && (partners?.length
          ? <div className="grid gap-4 sm:grid-cols-2">{partners.map((s) => <StudentCard key={s.user_id} s={s} />)}</div>
          : <p className="text-sm text-slate-500">No partners listed for {partnerTopic} yet — add it to your learning interests so others can find you.</p>)}
      </section>
      <input className="input max-w-xs" placeholder="Filter groups by topic" aria-label="Filter by topic"
        value={topic} onChange={(e) => setTopic(e.target.value)} />
      {isLoading ? <p className="text-slate-500">Loading groups…</p>
        : !data?.length ? <EmptyState title="No study groups yet">Create the first group for your topic.</EmptyState>
        : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((g: StudyGroup) => (
              <article key={g.id} className="card space-y-2">
                <Link to={`/study-groups/${g.id}`} className="font-semibold hover:text-indigo-700">{g.name}</Link>
                <p className="text-xs font-medium text-indigo-600">{g.topic}</p>
                <p className="line-clamp-2 text-sm text-slate-500">{g.goal || g.description}</p>
                <p className="text-xs text-slate-400">{g.member_count} members{g.weekly_target ? ` · ${g.weekly_target}` : ''}</p>
                {g.is_member
                  ? <Link className="btn-secondary !py-1.5 inline-block" to={`/study-groups/${g.id}`}>Open group</Link>
                  : <button type="button" className="btn-primary !py-1.5"
                      onClick={() => act(() => studyGroups.join(g.id), 'Joined study group.')}>Join</button>}
              </article>
            ))}
          </section>
        )}
    </div>
  );
}

export function StudyGroupDetailPage() {
  const { groupId = '' } = useParams();
  const queryClient = useQueryClient();
  const [note, setNote] = useState('');
  const [minutes, setMinutes] = useState('60');
  const [session, setSession] = useState({ kind: 'study', title: '', scheduled_at: '' });
  const [inviteUserId, setInviteUserId] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const { data: g, isLoading, error } = useQuery({
    queryKey: ['study-group', groupId], queryFn: () => studyGroups.get(groupId),
  });
  const { data: connections } = useQuery({
    queryKey: ['connections', 'accepted'],
    queryFn: () => network.connections('accepted'),
    enabled: !!g?.is_member,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['study-group', groupId] });
  if (isLoading) return <p className="text-slate-500">Loading group…</p>;
  if (error || !g) {
    // A private group is hidden from non-members, including invitees, so the
    // invitation (from your notifications) is accepted from here.
    return (
      <div className="max-w-xl space-y-4">
        <p role="alert" className="card text-red-700">
          This study group is private or no longer exists. If a member invited you,
          accept the invitation to join.
        </p>
        {notice && <Notice>{notice}</Notice>}
        <button type="button" className="btn-primary"
          onClick={async () => {
            try {
              await studyGroups.acceptInvite(groupId);
              setNotice('Invitation accepted. Loading the group…');
              refresh();
            } catch (e) {
              setNotice(e instanceof Error ? e.message : 'No invitation found for this group');
            }
          }}>
          Accept invitation</button>
      </div>
    );
  }
  return (
    <div className="max-w-4xl space-y-6">
      <PageHeader title={g.name} subtitle={`${g.topic} · ${g.member_count} members · ${g.total_minutes ?? 0} minutes logged`} />
      <section className="card space-y-2 text-sm">
        {g.goal && <p><strong>Goal:</strong> {g.goal}</p>}
        {g.weekly_target && <p><strong>Weekly target:</strong> {g.weekly_target}</p>}
        {g.description && <p className="text-slate-600">{g.description}</p>}
        {g.resources.length > 0 && (
          <p><strong>Resources:</strong>{' '}
            {g.resources.map((r) => <a key={r} className="mr-2 font-medium text-indigo-600" href={r} target="_blank" rel="noreferrer">{r}</a>)}
          </p>
        )}
        <p><strong>Members:</strong> {g.members?.map((m) => m.student?.name).filter(Boolean).join(', ')}</p>
        {!g.is_member && (
          <button type="button" className="btn-primary" onClick={async () => { await studyGroups.join(g.id); refresh(); }}>
            Join group</button>
        )}
        {g.is_member && (
          <div className="flex flex-wrap items-center gap-2 pt-2">
            <label className="sr-only" htmlFor="invite-connection">Invite a connection</label>
            <select id="invite-connection" className="input max-w-xs" value={inviteUserId}
              onChange={(e) => setInviteUserId(e.target.value)}>
              <option value="">Invite a connection…</option>
              {(connections ?? [])
                .filter((c) => !(g.members ?? []).some((m) => m.student?.user_id === c.student.user_id))
                .map((c) => (
                  <option key={c.connection_id} value={c.student.user_id}>{c.student.name}</option>
                ))}
            </select>
            <button type="button" className="btn-secondary" disabled={!inviteUserId}
              onClick={async () => {
                try {
                  await studyGroups.invite(g.id, inviteUserId);
                  setNotice('Invitation sent. They can accept it from their notifications.');
                  setInviteUserId('');
                } catch (e) {
                  setNotice(e instanceof Error ? e.message : 'Could not send invitation');
                }
              }}>
              Send invitation</button>
          </div>
        )}
      </section>
      {notice && <Notice>{notice}</Notice>}
      <section className="card space-y-3">
        <h2 className="font-semibold">Sessions</h2>
        {g.sessions?.length ? g.sessions.map((s) => (
          <p key={s.id} className="text-sm">
            <strong>{s.title}</strong> ({s.kind.replace('_', ' ')}) — {new Date(s.scheduled_at).toLocaleString()}
            {s.meeting_url && <> · <a className="font-medium text-indigo-600" href={s.meeting_url} target="_blank" rel="noreferrer">Join link</a></>}
          </p>
        )) : <p className="text-sm text-slate-500">No sessions scheduled yet.</p>}
        {g.is_member && (
          <div className="grid gap-3 sm:grid-cols-3">
            <select className="input" aria-label="Session type" value={session.kind}
              onChange={(e) => setSession({ ...session, kind: e.target.value })}>
              <option value="study">Study session</option>
              <option value="mock_interview">Mock interview</option>
              <option value="coding_practice">Coding practice</option>
              <option value="mentorship">Peer mentorship</option>
            </select>
            <input className="input" placeholder="Session title" aria-label="Session title"
              value={session.title} onChange={(e) => setSession({ ...session, title: e.target.value })} />
            <input className="input" type="datetime-local" aria-label="Session time"
              value={session.scheduled_at} onChange={(e) => setSession({ ...session, scheduled_at: e.target.value })} />
            <button type="button" className="btn-primary" disabled={!session.title || !session.scheduled_at}
              onClick={async () => {
                await studyGroups.session(g.id, {
                  ...session, scheduled_at: new Date(session.scheduled_at).toISOString(),
                });
                setSession({ kind: 'study', title: '', scheduled_at: '' });
                refresh();
              }}>Schedule session</button>
          </div>
        )}
      </section>
      <section className="card space-y-3">
        <h2 className="font-semibold">Progress check-ins</h2>
        {g.checkins?.map((c) => (
          <p key={c.id} className="text-sm">
            <strong>{c.author_name}</strong> · {c.minutes} min — {c.note}
            <span className="text-slate-400"> · {new Date(c.created_at).toLocaleDateString()}</span>
          </p>
        ))}
        {g.is_member && (
          <div className="flex flex-wrap gap-2">
            <input className="input flex-1" placeholder="What did you practise today?" aria-label="Check-in note"
              value={note} onChange={(e) => setNote(e.target.value)} />
            <input className="input !w-28" type="number" aria-label="Minutes" value={minutes}
              onChange={(e) => setMinutes(e.target.value)} />
            <button type="button" className="btn-primary" disabled={note.trim().length < 2}
              onClick={async () => {
                await studyGroups.checkin(g.id, note, Number(minutes) || 0);
                setNote(''); refresh();
              }}>Check in</button>
          </div>
        )}
      </section>
    </div>
  );
}

import { events, type AppEvent } from '../api/ecosystem';

const EVENT_CATEGORIES = [
  ['hackathon', 'Hackathons'], ['competition', 'Coding competitions'],
  ['workshop', 'Workshops'], ['webinar', 'Webinars'], ['festival', 'College festivals'],
  ['technical_event', 'Technical events'], ['internship', 'Internships'],
  ['placement', 'Placement opportunities'], ['open_source', 'Open-source programs'],
  ['scholarship', 'Scholarships'], ['other', 'Other'],
] as const;

function EventCard({ e }: { e: AppEvent }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['events'] });
  return (
    <article className="card space-y-2">
      <div className="flex items-start justify-between gap-2">
        <Link to={`/events/${e.id}`} className="font-semibold hover:text-indigo-700">{e.title}</Link>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
          e.verification_status === 'official' ? 'bg-teal-50 text-teal-800' : 'bg-amber-50 text-amber-800'}`}>
          {e.verification_status === 'official' ? '✓ Official' : 'Community submitted'}
        </span>
      </div>
      <p className="line-clamp-2 text-sm text-slate-500">{e.description}</p>
      <p className="text-xs text-slate-400">
        {new Date(e.starts_at).toLocaleString()} · {e.mode}
        {e.location ? ` · ${e.location}` : ''} · {e.registered_count} registered
        {e.registration_deadline ? ` · Register by ${new Date(e.registration_deadline).toLocaleDateString()}` : ''}
      </p>
      <div className="flex gap-2">
        {e.my_registration
          ? <button type="button" className="btn-secondary !py-1.5"
              onClick={async () => { await events.cancel(e.id); refresh(); }}>Cancel registration</button>
          : <button type="button" className="btn-primary !py-1.5"
              onClick={async () => { await events.register(e.id); refresh(); }}>Register</button>}
        <button type="button" className="btn-secondary !py-1.5"
          onClick={async () => { await events.save(e.id); refresh(); }}>
          {e.is_saved ? 'Saved' : 'Save'}</button>
      </div>
    </article>
  );
}

export function EventsPage() {
  const [category, setCategory] = useState('');
  const [mode, setMode] = useState('');
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    title: '', description: '', category: 'hackathon', mode: 'online',
    location: '', starts_at: '', registration_deadline: '', external_url: '',
  });
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['events', category, mode, q],
    queryFn: () => events.list({ category: category || undefined, mode: mode || undefined, q }),
  });
  return (
    <div className="space-y-6">
      <PageHeader title="Events & Opportunities"
        subtitle="Hackathons, workshops, internships and more — submitted by organisers and students. Official listings are verified; community listings are labelled."
        action={<button type="button" className="btn-primary" onClick={() => setShowForm(!showForm)}>
          {showForm ? 'Close' : 'Publish an event'}</button>} />
      {notice && <Notice>{notice}</Notice>}
      {showForm && (
        <section className="card max-w-3xl space-y-3">
          <input className="input" placeholder="Event title *" aria-label="Event title"
            value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <textarea className="input" rows={4} placeholder="Describe the event, eligibility and how to participate *"
            aria-label="Description" value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <div className="grid gap-3 sm:grid-cols-2">
            <select className="input" aria-label="Category" value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {EVENT_CATEGORIES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
            <select className="input" aria-label="Mode" value={form.mode}
              onChange={(e) => setForm({ ...form, mode: e.target.value })}>
              <option value="online">Online</option><option value="offline">Offline</option>
              <option value="hybrid">Hybrid</option>
            </select>
            <input className="input" placeholder="Location (if offline)" aria-label="Location"
              value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
            <input className="input" placeholder="External registration URL" aria-label="External URL"
              value={form.external_url} onChange={(e) => setForm({ ...form, external_url: e.target.value })} />
            <label className="text-sm">Starts *
              <input className="input mt-1" type="datetime-local" value={form.starts_at}
                onChange={(e) => setForm({ ...form, starts_at: e.target.value })} /></label>
            <label className="text-sm">Registration deadline
              <input className="input mt-1" type="datetime-local" value={form.registration_deadline}
                onChange={(e) => setForm({ ...form, registration_deadline: e.target.value })} /></label>
          </div>
          <button type="button" className="btn-primary"
            disabled={form.title.trim().length < 4 || !form.starts_at}
            onClick={async () => {
              try {
                await events.create({
                  ...form,
                  location: form.location || null, external_url: form.external_url || null,
                  starts_at: new Date(form.starts_at).toISOString(),
                  registration_deadline: form.registration_deadline
                    ? new Date(form.registration_deadline).toISOString() : null,
                });
                setNotice('Event published as a community listing. Official verification is done by the platform team.');
                setShowForm(false);
                queryClient.invalidateQueries({ queryKey: ['events'] });
              } catch (e) { setNotice(e instanceof Error ? e.message : 'Could not publish'); }
            }}>Publish event</button>
        </section>
      )}
      <div className="flex flex-wrap gap-3">
        <input className="input max-w-xs" placeholder="Search events" aria-label="Search events"
          value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input !w-auto" aria-label="Category" value={category}
          onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {EVENT_CATEGORIES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
        <select className="input !w-auto" aria-label="Mode" value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="">Online & offline</option>
          <option value="online">Online</option><option value="offline">Offline</option>
          <option value="hybrid">Hybrid</option>
        </select>
      </div>
      {isLoading ? <p className="text-slate-500">Loading events…</p>
        : isError ? (
          <div role="alert" className="card space-y-3 text-red-700">
            <p>Could not load events{error instanceof Error ? `: ${error.message}` : ''}. This is a loading error, not an empty listing.</p>
            <button type="button" className="btn-secondary" onClick={() => refetch()}>Retry</button>
          </div>
        )
        : !data?.length ? (
          <EmptyState title="No upcoming events listed yet">
            Nothing matches these filters right now. Listings are labelled Official (verified organiser)
            or Community-submitted — SkillBridge never invents events. Clear the filters, check back
            later, or publish a real event above.
          </EmptyState>
        ) : (
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((e) => <EventCard key={e.id} e={e} />)}
          </section>
        )}
    </div>
  );
}

export function EventDetailPage() {
  const { eventId = '' } = useParams();
  const { data: e, isLoading, error } = useQuery({
    queryKey: ['event', eventId], queryFn: () => events.get(eventId),
  });
  if (isLoading) return <p className="text-slate-500">Loading event…</p>;
  if (error || !e) return <p role="alert" className="card text-red-700">Event not found.</p>;
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title={e.title}
        subtitle={`${e.verification_status === 'official' ? '✓ Official listing' : 'Community-submitted listing'} · ${e.category.replace('_', ' ')}`} />
      <section className="card space-y-3 text-sm">
        <p className="whitespace-pre-wrap text-slate-700">{e.description}</p>
        <p><strong>When:</strong> {new Date(e.starts_at).toLocaleString()}</p>
        <p><strong>Mode:</strong> {e.mode}{e.location ? ` · ${e.location}` : ''}</p>
        {e.registration_deadline && <p><strong>Register by:</strong> {new Date(e.registration_deadline).toLocaleString()}</p>}
        <p><strong>Organiser:</strong> {e.organizer?.name ?? '—'}{e.institution_name ? ` · ${e.institution_name}` : ''}</p>
        <p><strong>Registered:</strong> {e.registered_count}{e.capacity ? ` / ${e.capacity}` : ''}</p>
        {e.external_url && (
          <a className="font-medium text-indigo-600" href={e.external_url} target="_blank" rel="noreferrer">
            External registration page</a>
        )}
        <EventCard e={e} />
      </section>
    </div>
  );
}

import { messaging } from '../api/ecosystem';

export function MessagesPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['message-conversations'], queryFn: messaging.conversations, refetchInterval: 15000,
  });
  const items = Array.isArray(data?.items) ? data.items : [];
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="Messages"
        subtitle="Direct messages with your connections. Updates refresh automatically." />
      {isLoading ? <p className="text-slate-500">Loading conversations…</p>
        : isError ? (
          <p role="alert" className="card text-red-700">Could not load conversations. Please try again shortly.</p>
        ) : !items.length ? (
          <EmptyState title="No conversations yet">
            Connect with a student from Discover, then message them from their profile.
          </EmptyState>
        ) : (
          <ul className="space-y-2">
            {items.map((c) => (
              <li key={c.conversation_id}>
                <Link to={`/messages/${c.student?.user_id}`}
                  className="card flex items-center justify-between gap-3 !py-3 hover:border-indigo-200">
                  <div className="min-w-0">
                    <p className="font-medium">{c.student?.name ?? 'Student'}
                      {c.student?.college ? <span className="text-slate-400"> · {c.student.college}</span> : null}</p>
                    <p className="truncate text-sm text-slate-500">{c.last_message ?? 'Say hello'}</p>
                  </div>
                  {c.unread > 0 && (
                    <span className="shrink-0 rounded-full bg-indigo-600 px-2 py-0.5 text-xs font-bold text-white">
                      {c.unread}</span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        )}
    </div>
  );
}

export function ConversationPage() {
  const { userId = '' } = useParams();
  const queryClient = useQueryClient();
  const [body, setBody] = useState('');
  const { data, isLoading, error } = useQuery({
    queryKey: ['messages', userId], queryFn: () => messaging.history(userId),
    refetchInterval: 8000,
  });
  if (isLoading) return <p className="text-slate-500">Loading conversation…</p>;
  if (error || !data) {
    return <p role="alert" className="card text-red-700">
      You can only message students you are connected with.</p>;
  }
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title={data.student?.name ?? 'Conversation'}
        subtitle={data.student?.college ?? undefined} />
      <section className="card flex max-h-[60vh] flex-col gap-2 overflow-y-auto" aria-live="polite">
        {!(data.messages ?? []).length && <p className="text-sm text-slate-500">No messages yet. Say hello!</p>}
        {(data.messages ?? []).map((m) => (
          <div key={m.id} className={`max-w-[80%] rounded-2xl px-3.5 py-2 text-sm ${
            m.is_mine ? 'self-end bg-indigo-600 text-white' : 'self-start bg-slate-100 text-slate-800'}`}>
            <p className="whitespace-pre-wrap">{m.body}</p>
            <p className={`mt-0.5 text-[11px] ${m.is_mine ? 'text-indigo-200' : 'text-slate-400'}`}>
              {new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</p>
          </div>
        ))}
      </section>
      <form className="flex gap-2" onSubmit={async (e) => {
        e.preventDefault();
        if (!body.trim()) return;
        await messaging.send(userId, body.trim());
        setBody('');
        queryClient.invalidateQueries({ queryKey: ['messages', userId] });
        queryClient.invalidateQueries({ queryKey: ['message-conversations'] });
      }}>
        <input className="input flex-1" placeholder="Write a message…" aria-label="Message"
          value={body} onChange={(e) => setBody(e.target.value)} />
        <button type="submit" className="btn-primary" disabled={!body.trim()}>Send</button>
      </form>
      <div className="flex gap-2">
        <button type="button" className="btn-secondary !py-1.5" onClick={() => {
          const reason = window.prompt('Why are you reporting this conversation?');
          if (reason) network.report('user', userId, reason);
        }}>Report</button>
        <button type="button" className="btn-secondary !py-1.5 text-red-600" onClick={async () => {
          if (window.confirm('Block this student?')) {
            await network.block(userId);
            queryClient.invalidateQueries({ queryKey: ['message-conversations'] });
          }
        }}>Block</button>
      </div>
    </div>
  );
}

import { accountability } from '../api/ecosystem';

export function AccountabilityPage() {
  const queryClient = useQueryClient();
  const [goal, setGoal] = useState({ title: '', category: 'dsa', target_count: '10', is_shared: false });
  const [activity, setActivity] = useState({ kind: 'dsa', note: '', minutes: '60' });
  const { data, isLoading } = useQuery({
    queryKey: ['accountability'], queryFn: accountability.summary,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['accountability'] });
    queryClient.invalidateQueries({ queryKey: ['eco-dashboard'] });
  };
  if (isLoading || !data) return <p className="text-slate-500">Loading your progress…</p>;
  return (
    <div className="space-y-6">
      <PageHeader title="Career Accountability"
        subtitle="Weekly goals, daily activity, DSA practice and accountability partners — built on your real activity, never invented scores." />
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[['Learning streak', `${data.streak_days} day${data.streak_days === 1 ? '' : 's'}`],
          ['Minutes this week', String(data.minutes_last_7_days)],
          ['DSA sessions this week', String(data.dsa_sessions_last_7_days)],
          ['Goals completed', String(data.goals_completed)]].map(([label, value]) => (
          <div key={label} className="card">
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-1 text-3xl font-bold">{value}</p>
          </div>
        ))}
      </section>
      <section className="card max-w-3xl space-y-3">
        <h2 className="font-semibold">This week's goals</h2>
        {!data.goals.length && <p className="text-sm text-slate-500">No goals yet — set your first weekly goal below.</p>}
        {data.goals.map((g) => (
          <div key={g.id} className="space-y-1">
            <div className="flex items-center justify-between gap-3 text-sm">
              <span>{g.completed ? '✅ ' : ''}{g.title}
                <span className="text-slate-400"> · {g.category}{g.is_shared ? ' · shared with partners' : ''}</span></span>
              <span className="flex items-center gap-2">
                <strong>{g.progress_count}/{g.target_count}</strong>
                {!g.completed && (
                  <button type="button" className="btn-secondary !px-2 !py-0.5"
                    onClick={async () => { await accountability.progress(g.id); refresh(); }}>+1</button>
                )}
                <button type="button" className="text-red-500" aria-label={`Delete ${g.title}`}
                  onClick={async () => { await accountability.deleteGoal(g.id); refresh(); }}>✕</button>
              </span>
            </div>
            <div className="h-2 rounded-full bg-slate-100">
              <div className="h-2 rounded-full bg-teal-500"
                style={{ width: `${Math.min(100, (g.progress_count / g.target_count) * 100)}%` }} />
            </div>
          </div>
        ))}
        <div className="grid gap-3 pt-2 sm:grid-cols-4">
          <input className="input sm:col-span-2" placeholder="New goal (e.g. Solve 25 DSA problems)"
            aria-label="Goal title" value={goal.title}
            onChange={(e) => setGoal({ ...goal, title: e.target.value })} />
          <select className="input" aria-label="Goal category" value={goal.category}
            onChange={(e) => setGoal({ ...goal, category: e.target.value })}>
            <option value="dsa">DSA</option><option value="learning">Learning</option>
            <option value="project">Project</option><option value="interview">Interview prep</option>
            <option value="skill">Skill</option><option value="other">Other</option>
          </select>
          <input className="input" type="number" aria-label="Target count" value={goal.target_count}
            onChange={(e) => setGoal({ ...goal, target_count: e.target.value })} />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={goal.is_shared}
            onChange={(e) => setGoal({ ...goal, is_shared: e.target.checked })} />
          Share with accountability partners (your connections)
        </label>
        <button type="button" className="btn-primary" disabled={goal.title.trim().length < 3}
          onClick={async () => {
            await accountability.createGoal({ ...goal, target_count: Number(goal.target_count) || 1 });
            setGoal({ title: '', category: 'dsa', target_count: '10', is_shared: false });
            refresh();
          }}>Add goal</button>
      </section>
      <section className="card max-w-3xl space-y-3">
        <h2 className="font-semibold">Log today's activity</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <select className="input" aria-label="Activity type" value={activity.kind}
            onChange={(e) => setActivity({ ...activity, kind: e.target.value })}>
            <option value="dsa">DSA practice</option><option value="learning">Learning</option>
            <option value="project">Project work</option><option value="interview">Interview prep</option>
            <option value="assessment">Assessment</option><option value="community">Community</option>
          </select>
          <input className="input sm:col-span-2" placeholder="What did you do?" aria-label="Activity note"
            value={activity.note} onChange={(e) => setActivity({ ...activity, note: e.target.value })} />
          <input className="input" type="number" aria-label="Minutes" value={activity.minutes}
            onChange={(e) => setActivity({ ...activity, minutes: e.target.value })} />
        </div>
        <button type="button" className="btn-primary"
          onClick={async () => {
            await accountability.logActivity(activity.kind, activity.note, Number(activity.minutes) || 0);
            setActivity({ ...activity, note: '' });
            refresh();
          }}>Log activity</button>
        {data.recent_activity.length > 0 && (
          <ul className="text-sm text-slate-600">
            {data.recent_activity.map((a, i) => (
              <li key={i}>{new Date(a.date).toLocaleDateString()} · {a.kind} · {a.minutes} min{a.note ? ` — ${a.note}` : ''}</li>
            ))}
          </ul>
        )}
      </section>
      {data.partners.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold">Accountability partners</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {data.partners.map((p) => (
              <div key={p.student.user_id} className="card space-y-2">
                <Link className="font-semibold text-indigo-700" to={`/students/${p.student.user_id}/public`}>
                  {p.student.name}</Link>
                {p.shared_goals.length
                  ? p.shared_goals.map((g) => (
                    <p key={g.id} className="text-sm text-slate-600">
                      {g.completed ? '✅ ' : ''}{g.title} — {g.progress_count}/{g.target_count}</p>
                  ))
                  : <p className="text-sm text-slate-400">No shared goals this week.</p>}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export function EcosystemDashboardWidgets() {
  const { data } = useQuery({ queryKey: ['eco-dashboard'], queryFn: accountability.dashboard });
  if (!data) return null;
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold">Your student ecosystem</h2>
        <p className="text-sm text-slate-500">
          🔥 {data.streak_days}-day streak · {data.unread_messages} unread messages ·{' '}
          {data.unread_notifications} notifications
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card space-y-2">
          <h3 className="font-semibold">Connection requests</h3>
          {data.pending_connections.length
            ? data.pending_connections.map((c) => (
              <p key={c.connection_id} className="text-sm">
                <Link className="font-medium text-indigo-600" to={`/students/${c.student.user_id}/public`}>
                  {c.student.name}</Link> wants to connect</p>
            ))
            : <p className="text-sm text-slate-500">No pending requests.</p>}
          <Link className="text-sm font-semibold text-indigo-600" to="/connections">My network →</Link>
        </div>
        <div className="card space-y-2">
          <h3 className="font-semibold">Recommended students</h3>
          {data.recommended_students.slice(0, 3).map((s) => (
            <p key={s.user_id} className="text-sm">
              <Link className="font-medium text-indigo-600" to={`/students/${s.user_id}/public`}>{s.name}</Link>
              {s.college ? <span className="text-slate-400"> · {s.college}</span> : null}</p>
          ))}
          <Link className="text-sm font-semibold text-indigo-600" to="/discover">Discover students →</Link>
        </div>
        <div className="card space-y-2">
          <h3 className="font-semibold">Projects recruiting</h3>
          {data.recommended_projects.slice(0, 3).map((p) => (
            <p key={p.id} className="text-sm">
              <Link className="font-medium text-indigo-600" to={`/collab-projects/${p.id}`}>{p.title}</Link>
              <span className="text-slate-400"> · {p.roles_needed.join(', ')}</span></p>
          ))}
          {!data.recommended_projects.length && <p className="text-sm text-slate-500">No open projects yet.</p>}
          <Link className="text-sm font-semibold text-indigo-600" to="/collab-projects">Project marketplace →</Link>
        </div>
        <div className="card space-y-2">
          <h3 className="font-semibold">Upcoming events</h3>
          {data.upcoming_events.slice(0, 3).map((e) => (
            <p key={e.id} className="text-sm">
              <Link className="font-medium text-indigo-600" to={`/events/${e.id}`}>{e.title}</Link>
              <span className="text-slate-400"> · {new Date(e.starts_at).toLocaleDateString()}</span></p>
          ))}
          {!data.upcoming_events.length && <p className="text-sm text-slate-500">No upcoming events listed.</p>}
          <Link className="text-sm font-semibold text-indigo-600" to="/events">Events & opportunities →</Link>
        </div>
        <div className="card space-y-2">
          <h3 className="font-semibold">Weekly goals</h3>
          {data.weekly_goals.slice(0, 3).map((g) => (
            <p key={g.id} className="text-sm">{g.completed ? '✅ ' : ''}{g.title} — {g.progress_count}/{g.target_count}</p>
          ))}
          {!data.weekly_goals.length && <p className="text-sm text-slate-500">Set your first weekly goal.</p>}
          <Link className="text-sm font-semibold text-indigo-600" to="/accountability">Accountability →</Link>
        </div>
        <div className="card space-y-2">
          <h3 className="font-semibold">Communities</h3>
          {data.communities.slice(0, 4).map((c) => (
            <p key={c.id} className="text-sm">
              <Link className="font-medium text-indigo-600" to={`/communities/${c.id}`}>{c.name}</Link>
              <span className="text-slate-400"> · {c.member_count} members</span></p>
          ))}
          <Link className="text-sm font-semibold text-indigo-600" to="/communities">All communities →</Link>
        </div>
      </div>
    </section>
  );
}
