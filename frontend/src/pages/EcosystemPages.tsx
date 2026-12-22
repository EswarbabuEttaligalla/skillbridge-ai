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
