import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar, BarChart, CartesianGrid, Legend, PolarAngleAxis, PolarGrid,
  Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { platform } from '../api/platform';
import { EmptyState, Notice, PageHeader } from '../components/ui';

export function SkillGapPage() {
  const [role, setRole] = useState('');
  const { data: careers } = useQuery({ queryKey: ['careers'], queryFn: platform.careers });
  const { data: report, isLoading, error } = useQuery({
    queryKey: ['skill-gap', role],
    queryFn: () => platform.skillGap(role || undefined),
  });
  const { data: adaptive } = useQuery({ queryKey: ['adaptive'], queryFn: platform.adaptiveLearning });
  const chartData = (report?.items ?? []).map((item) => ({
    skill: item.skill,
    Verified: item.verified_proficiency ?? 0,
    Required: item.required_proficiency,
  }));

  return (
    <div className="space-y-6">
      <PageHeader title="Skill Gap Analysis"
        subtitle="Gap = max(0, Required − Verified). Only assessment-verified proficiency counts as verified; weaker evidence is shown separately and never silently scored." />
      <div className="max-w-md">
        <label className="label" htmlFor="gap-role">Target career role</label>
        <select id="gap-role" className="input" value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="">My primary target role</option>
          {(careers ?? []).map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
        </select>
      </div>
      {adaptive && (
        <section className="card space-y-2" aria-label="Adaptive learning">
          <h2 className="font-semibold">Adaptive learning</h2>
          <p className="text-xs text-slate-500">Engine: local-deterministic-nlp · recommendations never change verified proficiency.</p>
          <p className="text-sm">{adaptive.roadmap_adaptation}</p>
          {adaptive.revise_next && <p className="text-sm">Revise next: <strong>{adaptive.revise_next.topic}</strong> (latest {adaptive.revise_next.latest_score}%)</p>}
          {(adaptive.spaced_repetition ?? []).slice(0, 5).map((s: any) => (
            <p key={s.topic} className="text-sm text-slate-600">{s.topic}: review by {s.due_date}{s.overdue ? ' (overdue)' : ''} — {s.reason}</p>
          ))}
          {(adaptive.neglected_goals ?? []).map((g: any) => (
            <p key={g.title} className="text-sm text-amber-700">Neglected goal: {g.title} ({g.progress}) — {g.suggestion}</p>
          ))}
        </section>
      )}
      {isLoading && <p className="text-slate-500">Calculating your skill gaps…</p>}
      {error && <Notice tone="error">Could not load skill-gap analysis.</Notice>}
      {report && (
        <>
          <section className="grid gap-5 sm:grid-cols-3">
            <div className="card">
              <p className="text-sm font-medium text-slate-500">Verified coverage</p>
              <p className="mt-1 text-4xl font-bold">{report.weighted_coverage_percent}%</p>
              {report.verified_skill_count === 0 && <p className="mt-1 text-xs text-slate-500">No skills verified yet — take an assessment to establish your baseline. Resume and self-reported skills do not count here.</p>}
              <p className="mt-1 text-sm text-slate-500">{report.readiness_note}</p>
            </div>
            <div className="card">
              <p className="text-sm font-medium text-slate-500">Skills verified</p>
              <p className="mt-1 text-4xl font-bold">{report.verified_skill_count}<span className="text-lg text-slate-400"> / {report.total_skill_count}</span></p>
              <Link to="/assessments" className="mt-1 inline-block text-sm font-semibold text-indigo-600">Take an assessment →</Link>
            </div>
            <div className="card">
              <p className="text-sm font-medium text-slate-500">Strengths (requirement met)</p>
              <p className="mt-1 text-4xl font-bold">{report.strengths.length}</p>
              <p className="mt-1 text-sm text-slate-500">
                {report.strengths.map((s) => s.skill).join(', ') || 'Verify skills to reveal strengths.'}
              </p>
            </div>
          </section>

          <section className="grid gap-5 xl:grid-cols-2">
            <div className="card">
              <h2 className="font-semibold">Verified vs required (radar)</h2>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={chartData}>
                    <PolarGrid />
                    <PolarAngleAxis dataKey="skill" tick={{ fontSize: 11 }} />
                    <Radar name="Verified" dataKey="Verified" stroke="#4f46e5" fill="#4f46e5" fillOpacity={0.35} />
                    <Radar name="Required" dataKey="Required" stroke="#0d9488" fill="#0d9488" fillOpacity={0.15} />
                    <Legend />
                    <Tooltip />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <h2 className="font-semibold">Current vs target proficiency</h2>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" domain={[0, 10]} />
                    <YAxis type="category" dataKey="skill" width={110} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Verified" fill="#4f46e5" />
                    <Bar dataKey="Required" fill="#99f6e4" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          <section className="card">
            <h2 className="font-semibold">Priority gaps for {report.career_role}</h2>
            {report.priority_gaps.length === 0
              ? <p className="mt-2 text-sm text-slate-600">All verified requirements are met for this role. Consider a stretch role or deeper projects.</p>
              : (
                <ul className="mt-4 divide-y divide-slate-100">
                  {report.priority_gaps.map((item) => (
                    <li key={item.skill} className="py-3 text-sm">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <p className="font-semibold">{item.skill}
                          {item.is_preferred && <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">Preferred</span>}
                          <span className={`ml-2 rounded-full px-2 py-0.5 text-xs font-semibold ${
                            item.status === 'not_verified' ? 'bg-amber-50 text-amber-700' : 'bg-red-50 text-red-700'}`}>
                            {item.status === 'not_verified' ? 'Not yet verified' : `Gap ${item.gap}`}
                          </span>
                        </p>
                        <p className="text-slate-500">
                          Verified {item.verified_proficiency ?? '—'} / Required {item.required_proficiency}
                        </p>
                      </div>
                      <p className="mt-1 text-slate-600">{item.explanation}</p>
                      {item.evidence.length > 0 && (
                        <p className="mt-1 text-xs text-slate-400">
                          Evidence: {item.evidence.map((e) => `${e.type} ${e.proficiency}/10`).join(' · ')}
                        </p>
                      )}
                      {item.resource_url && (
                        <a className="mt-1 inline-block font-medium text-indigo-600 hover:underline"
                          href={item.resource_url} target="_blank" rel="noreferrer">
                          {item.resource_title} ↗
                        </a>
                      )}
                    </li>
                  ))}
                </ul>
              )}
          </section>
        </>
      )}
    </div>
  );
}

export function MySkillsPage() {
  const queryClient = useQueryClient();
  const [skill, setSkill] = useState('');
  const [proficiency, setProficiency] = useState(5);
  const [notice, setNotice] = useState<string | null>(null);
  const { data, isLoading } = useQuery({ queryKey: ['my-skills'], queryFn: platform.mySkills });
  const { data: taxonomy } = useQuery({ queryKey: ['taxonomy'], queryFn: platform.taxonomy });
  const allSkills = (taxonomy ?? []).flatMap((c) => c.skills.map((s) => s.name));

  const selfReport = useMutation({
    mutationFn: () => platform.selfReport(skill, proficiency),
    onSuccess: () => {
      setNotice('Self-reported skill saved. Take an assessment to verify it.');
      queryClient.invalidateQueries({ queryKey: ['my-skills'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not save'),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="My Skills"
        subtitle="Every skill shows its evidence type and confidence. Resume mentions and self-reports are signals; assessments verify." />
      {notice && <Notice>{notice}</Notice>}
      <form className="card flex flex-wrap items-end gap-4"
        onSubmit={(e) => { e.preventDefault(); if (skill) selfReport.mutate(); }}>
        <div className="min-w-0 flex-1 sm:min-w-[220px]">
          <label className="label" htmlFor="self-skill">Self-report a skill</label>
          <select id="self-skill" required className="input" value={skill}
            onChange={(e) => setSkill(e.target.value)}>
            <option value="">Select a skill</option>
            {allSkills.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="self-prof">Proficiency (0–10): {proficiency}</label>
          <input id="self-prof" type="range" min={0} max={10} step={0.5} value={proficiency}
            onChange={(e) => setProficiency(Number(e.target.value))} />
        </div>
        <button className="btn-primary" disabled={selfReport.isPending}>Save self-report</button>
      </form>

      {isLoading && <p className="text-slate-500">Loading your skills…</p>}
      {data && data.skills.length === 0 && (
        <EmptyState title="No skill evidence yet">
          Upload a resume, self-report skills, or take an assessment to start building evidence.
        </EmptyState>
      )}
      {data && data.skills.length > 0 && (
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.skills.map((entry) => (
            <article key={entry.skill} className="card">
              <div className="flex items-baseline justify-between gap-2">
                <h2 className="font-semibold">{entry.skill}</h2>
                <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                  entry.verified_proficiency !== null
                    ? 'bg-teal-50 text-teal-700' : 'bg-amber-50 text-amber-700'}`}>
                  {entry.verified_proficiency !== null
                    ? `Verified ${entry.verified_proficiency}/10` : 'Not verified'}
                </span>
              </div>
              <ul className="mt-3 space-y-1.5 text-sm text-slate-600">
                {entry.evidence.map((e) => (
                  <li key={e.type} className="flex justify-between gap-3">
                    <span>{e.type.replaceAll('_', ' ')}</span>
                    <span>{e.proficiency}/10 · {Math.round(e.confidence * 100)}% confidence</span>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}

export function CareersPage() {
  const [selected, setSelected] = useState<string[]>([]);
  const { data: careers, isLoading } = useQuery({ queryKey: ['careers'], queryFn: platform.careers });
  const { data: comparison } = useQuery({
    queryKey: ['career-compare', selected.join(',')],
    queryFn: () => platform.compareCareers(selected),
    enabled: selected.length >= 2,
  });
  const toggle = (name: string) =>
    setSelected((current) => current.includes(name)
      ? current.filter((n) => n !== name) : [...current, name].slice(0, 4));

  return (
    <div className="space-y-6">
      <PageHeader title="Career Explorer"
        subtitle="Role requirements are editable platform defaults, not universal hiring standards. Select up to four roles to compare your verified coverage and transferable skills." />
      {comparison && (
        <section className="card">
          <h2 className="font-semibold">Your comparison</h2>
          <div className="mt-3 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {comparison.roles.map((role) => (
              <div key={role.career_role} className="rounded-2xl bg-slate-50 p-4">
                <p className="font-semibold">{role.career_role}</p>
                <p className="mt-1 text-3xl font-bold">{role.weighted_coverage_percent}%</p>
                <p className="text-sm text-slate-500">verified coverage</p>
                <p className="mt-2 text-sm text-slate-600">Top gaps: {role.top_gaps.join(', ') || 'none'}</p>
              </div>
            ))}
          </div>
          <p className="mt-4 text-sm text-slate-600">
            <strong>Transferable skills across these roles:</strong>{' '}
            {comparison.transferable_skills.join(', ') || 'None in common'}
          </p>
        </section>
      )}
      {isLoading && <p className="text-slate-500">Loading careers…</p>}
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(careers ?? []).map((career) => (
          <article key={career.id} className="card flex flex-col">
            <div className="flex items-start justify-between gap-3">
              <h2 className="font-semibold">{career.name}</h2>
              <label className="flex items-center gap-1.5 text-sm text-slate-500">
                <input type="checkbox" checked={selected.includes(career.name)}
                  onChange={() => toggle(career.name)} />
                Compare
              </label>
            </div>
            <p className="mt-1 text-sm text-slate-600">{career.description}</p>
            <ul className="mt-3 flex-1 space-y-1.5 text-sm">
              {career.requirements.map((req) => (
                <li key={req.skill} className="flex justify-between gap-3">
                  <span>{req.skill}{req.is_preferred && <span className="text-slate-400"> (preferred)</span>}</span>
                  <span className="font-medium">{req.required_proficiency}/10</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-slate-400">Fundamentals: {career.fundamentals.join(' · ')}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
