import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { platform, type Interview, type ProjectRec } from '../api/platform';
import { EmptyState, Notice, PageHeader } from '../components/ui';

export function RoadmapPage() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const { data: roadmap, isLoading } = useQuery({
    queryKey: ['roadmap'], queryFn: platform.currentRoadmap,
  });
  const generate = useMutation({
    mutationFn: () => platform.generateRoadmap(),
    onSuccess: () => {
      setNotice('Roadmap generated from your current verified skill gaps.');
      queryClient.invalidateQueries({ queryKey: ['roadmap'] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not generate roadmap'),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Learning Roadmap"
        subtitle="Generated from your measured skill gaps and sized to your declared weekly study hours. Regenerate after new assessments to recalculate priorities."
        action={<button className="btn-primary" disabled={generate.isPending}
          onClick={() => generate.mutate()}>
          {generate.isPending ? 'Generating…' : roadmap ? 'Regenerate roadmap' : 'Generate roadmap'}
        </button>} />
      {notice && <Notice tone={notice.startsWith('Roadmap') ? 'success' : 'error'}>{notice}</Notice>}
      {isLoading && <p className="text-slate-500">Loading roadmap…</p>}
      {!isLoading && !roadmap && (
        <EmptyState title="No roadmap yet">
          Complete an assessment first so the roadmap is based on verified gaps, then generate it.
          <div className="mt-3"><Link to="/assessments" className="btn-secondary">Go to assessments</Link></div>
        </EmptyState>
      )}
      {roadmap && (
        <>
          <section className="card">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <h2 className="font-semibold">{roadmap.career_role} roadmap · {roadmap.weekly_hours} hrs/week</h2>
              <p className="text-sm text-slate-500">
                {roadmap.completed_tasks}/{roadmap.total_tasks} tasks · {roadmap.progress_percent}% complete
              </p>
            </div>
            <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-slate-100" role="progressbar"
              aria-valuenow={roadmap.progress_percent} aria-valuemax={100} aria-label="Roadmap progress">
              <div className="h-full bg-teal-500 transition-all" style={{ width: `${roadmap.progress_percent}%` }} />
            </div>
          </section>
          {roadmap.weeks.map((week) => (
            <section key={week.week} className="card">
              <h2 className="font-semibold">
                Week {week.week}: {week.tasks[0]?.skill}
                <span className="ml-2 text-sm font-normal text-slate-500">
                  {week.tasks.reduce((sum, t) => sum + t.estimated_hours, 0).toFixed(1)} hours planned
                </span>
              </h2>
              <ul className="mt-4 space-y-3">
                {week.tasks.map((task) => (
                  <li key={task.id} className="flex flex-wrap items-start justify-between gap-3 rounded-2xl bg-slate-50 p-4">
                    <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-3">
                      <input type="checkbox" className="mt-1 h-4 w-4"
                        checked={task.status === 'completed'}
                        onChange={async (e) => {
                          await platform.updateTask(task.id, e.target.checked ? 'completed' : 'pending');
                          queryClient.invalidateQueries({ queryKey: ['roadmap'] });
                        }} />
                      <span>
                        <span className={`font-medium ${task.status === 'completed' ? 'text-slate-400 line-through' : ''}`}>
                          {task.title}
                        </span>
                        <span className="block text-sm text-slate-500">
                          {task.day_label} · {task.task_type} · ~{task.estimated_hours}h
                          {task.resource_url && (
                            <> · <a className="font-medium text-indigo-600 hover:underline"
                              href={task.resource_url} target="_blank" rel="noreferrer">
                              {task.resource_title} ↗</a></>
                          )}
                        </span>
                      </span>
                    </label>
                    <span className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-slate-500">
                      {task.status.replace('_', ' ')}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </div>
  );
}

export function InterviewsPage() {
  const queryClient = useQueryClient();
  const [category, setCategory] = useState('Backend Development');
  const [difficulty, setDifficulty] = useState('medium');
  const [interview, setInterview] = useState<Interview | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);

  const { data: categories } = useQuery({
    queryKey: ['interview-categories'], queryFn: platform.interviewCategories,
  });
  const { data: history } = useQuery({ queryKey: ['interviews'], queryFn: platform.interviews });
  const { data: coach } = useQuery({ queryKey: ['interview-coach'], queryFn: platform.interviewCoach });

  const start = useMutation({
    mutationFn: () => platform.startInterview(category, difficulty),
    onSuccess: (created) => { setInterview(created); setAnswers({}); setNotice(null); },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not start interview'),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Interview Practice"
        subtitle="Rubric-scored mock interviews. Coding answers are judged by test cases in a sandbox, not by opinion alone." />
      {notice && <Notice tone="error">{notice}</Notice>}
      {coach && coach.sessions > 0 && (
        <section className="card" aria-label="Interview coach plan">
          <h2 className="font-semibold">Interview coach plan</h2>
          <p className="text-xs text-slate-500">Engine: local-deterministic-nlp · rubric-based, explainable scoring.</p>
          <ul className="mt-2 list-disc pl-5 text-sm">
            {(coach.preparation_plan ?? []).map((item: any) => (
              <li key={item.focus}><strong>{item.focus}:</strong> {item.action} <span className="text-slate-500">({item.why})</span></li>
            ))}
          </ul>
        </section>
      )}

      {!interview || interview.status === 'completed' ? (
        <section className="card">
          <h2 className="font-semibold">Start a mock interview</h2>
          <div className="mt-4 flex flex-wrap items-end gap-4">
            <div className="min-w-0 sm:min-w-[240px]">
              <label className="label" htmlFor="interview-category">Category</label>
              <select id="interview-category" className="input" value={category}
                onChange={(e) => setCategory(e.target.value)}>
                {(categories?.categories ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="interview-difficulty">Difficulty</label>
              <select id="interview-difficulty" className="input" value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}>
                <option value="easy">Easy (2 questions)</option>
                <option value="medium">Medium (3 questions)</option>
                <option value="hard">Hard (4 questions)</option>
              </select>
            </div>
            <button className="btn-primary" disabled={start.isPending} onClick={() => start.mutate()}>
              {start.isPending ? 'Starting…' : 'Start interview'}
            </button>
          </div>
          {interview?.status === 'completed' && (
            <div className="mt-5 rounded-2xl bg-teal-50 p-4 text-sm text-teal-900">
              <p className="font-semibold">{interview.category} complete — {interview.overall_score}/10</p>
              {(interview.feedback.recommended_revision ?? []).map((r) => <p key={r} className="mt-1">{r}</p>)}
            </div>
          )}
        </section>
      ) : (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold">{interview.category} · {interview.difficulty}</h2>
          {(interview.questions ?? []).map((question) => (
            <article key={question.id} className="card">
              <p className="text-sm font-medium text-slate-500">Question {question.position}</p>
              <p className="mt-1 font-medium">{question.prompt}</p>
              {question.answer ? (
                <div className="mt-3 rounded-2xl bg-slate-50 p-4 text-sm">
                  <p className="font-semibold">Score: {question.score}/10</p>
                  <p className="mt-1 text-slate-600">
                    {String(question.evaluation.feedback ?? '')}
                  </p>
                  {Array.isArray(question.evaluation.missing_concepts)
                    && question.evaluation.missing_concepts.length > 0 && (
                    <p className="mt-1 text-slate-500">
                      Missing concepts: {(question.evaluation.missing_concepts as string[]).join(', ')}
                    </p>
                  )}
                  {Array.isArray(question.evaluation.follow_up_questions) && (
                    <ul className="mt-2 list-disc pl-5 text-slate-600">
                      {(question.evaluation.follow_up_questions as string[]).map((f) => <li key={f}>{f}</li>)}
                    </ul>
                  )}
                  {Array.isArray(question.evaluation.improvement_suggestions) && (
                    <ul className="mt-1 list-disc pl-5 text-slate-500">
                      {(question.evaluation.improvement_suggestions as string[]).map((s) => <li key={s}>{s}</li>)}
                    </ul>
                  )}
                </div>
              ) : (
                <form className="mt-4 space-y-3" onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const updated = await platform.answerInterview(
                      interview.id, question.id, answers[question.id] ?? '');
                    setInterview(updated);
                    if (updated.status === 'completed') {
                      queryClient.invalidateQueries({ queryKey: ['interviews'] });
                    }
                  } catch (err) {
                    setNotice(err instanceof Error ? err.message : 'Could not submit answer');
                  }
                }}>
                  <label className="sr-only" htmlFor={`answer-${question.id}`}>Your answer</label>
                  <textarea id={`answer-${question.id}`} required rows={7}
                    className={`input ${question.question_type === 'coding' ? 'font-mono' : ''}`}
                    placeholder={question.question_type === 'coding'
                      ? 'def solve(...):\n    ...'
                      : 'Structure your answer: approach first, then details and an example…'}
                    value={answers[question.id] ?? ''}
                    onChange={(e) => setAnswers({ ...answers, [question.id]: e.target.value })} />
                  <button className="btn-primary">Submit answer</button>
                </form>
              )}
            </article>
          ))}
        </section>
      )}

      {history && history.trend.length > 0 && (
        <section className="card">
          <h2 className="font-semibold">Performance trend</h2>
          <div className="mt-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={history.trend.map((t, i) => ({ ...t, n: i + 1 }))}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="n" label={{ value: 'Interview', position: 'insideBottom', offset: -2 }} />
                <YAxis domain={[0, 10]} />
                <Tooltip />
                <Line type="monotone" dataKey="score" stroke="#4f46e5" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}

      <section>
        <h2 className="mb-3 text-lg font-semibold">Interview history</h2>
        {history && history.interviews.length === 0 && (
          <EmptyState title="No interviews yet">Your completed mock interviews and scores will appear here.</EmptyState>
        )}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {(history?.interviews ?? []).map((item) => (
            <article key={item.id} className="card">
              <p className="font-semibold">{item.category}</p>
              <p className="mt-1 text-sm text-slate-500">
                {item.difficulty} · {item.status}
                {item.overall_score !== null ? ` · ${item.overall_score}/10` : ''}
              </p>
              {item.status !== 'completed' && (
                <button className="btn-primary mt-3" onClick={async () => {
                  try { setInterview(await platform.getInterview(item.id)); setNotice(null); }
                  catch (e) { setNotice(e instanceof Error ? e.message : 'Could not resume interview'); }
                }}>Resume interview</button>
              )}
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [github, setGithub] = useState<Record<string, string>>({});
  const { data, isLoading } = useQuery({
    queryKey: ['project-recommendations'], queryFn: platform.recommendations,
  });

  const update = async (project: ProjectRec, body: Record<string, unknown>) => {
    try {
      await platform.updateProject(project.id, body);
      setNotice(`Updated “${project.title}”.`);
      queryClient.invalidateQueries({ queryKey: ['project-recommendations'] });
    } catch (e) {
      setNotice(e instanceof Error ? e.message : 'Could not update project');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Project Recommendations"
        subtitle={data ? `Ranked by how directly they address your verified gaps for ${data.target_role}, plus skills you already have evidence for.` : 'Ranked against your verified skill gaps.'} />
      {notice && <Notice>{notice}</Notice>}
      {isLoading && <p className="text-slate-500">Ranking projects for you…</p>}
      <section className="grid gap-4 lg:grid-cols-2">
        {(data?.projects ?? []).map((project) => (
          <article key={project.id} className="card flex flex-col">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="font-semibold">{project.title}</h2>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                {project.category} · {project.difficulty}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-600">{project.problem_statement}</p>
            <p className="mt-1 text-sm text-slate-500">{project.use_case}</p>
            {project.recommendation && (
              <p className="mt-3 rounded-xl bg-indigo-50 px-3 py-2 text-sm text-indigo-800">
                {project.recommendation.reason}
              </p>
            )}
            <p className="mt-3 text-sm"><strong>Skills:</strong> {project.required_skills.join(', ')}</p>
            <p className="mt-1 text-sm"><strong>Technologies:</strong> {project.technologies.join(', ')}</p>
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer font-medium text-indigo-600">Milestones & deliverables</summary>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-600">
                {project.milestones.map((m) => <li key={m}>{m}</li>)}
              </ul>
              <p className="mt-2 text-slate-600"><strong>Deliverables:</strong> {project.deliverables.join('; ')}</p>
              <p className="mt-1 text-slate-600"><strong>You will learn:</strong> {project.learning_objectives.join(', ')}</p>
            </details>
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              {project.student_status && (
                <span className="rounded-full bg-teal-50 px-2.5 py-1 text-xs font-semibold text-teal-700">
                  {project.student_status.replace('_', ' ')} · {project.progress_percent}%
                </span>
              )}
              <button className="btn-secondary !py-1.5" onClick={() => update(project, { status: 'saved' })}>Save</button>
              <button className="btn-secondary !py-1.5"
                onClick={() => update(project, { status: 'in_progress', progress_percent: Math.max(project.progress_percent, 10) })}>
                Start
              </button>
              <button className="btn-primary !py-1.5"
                onClick={() => update(project, {
                  status: 'completed',
                  github_url: github[project.id] || project.github_url || undefined,
                })}>
                Mark complete
              </button>
            </div>
            <div className="mt-3">
              <label className="sr-only" htmlFor={`github-${project.id}`}>GitHub URL for {project.title}</label>
              <input id={`github-${project.id}`} className="input" placeholder="GitHub URL (optional, for evidence)"
                value={github[project.id] ?? project.github_url ?? ''}
                onChange={(e) => setGithub({ ...github, [project.id]: e.target.value })} />
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
