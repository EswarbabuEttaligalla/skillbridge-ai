import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { platform, type Attempt, type Question } from '../api/platform';
import { EmptyState, Notice, PageHeader } from '../components/ui';

export default function AssessmentsPage() {
  const queryClient = useQueryClient();
  const [category, setCategory] = useState('Python');
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const [answer, setAnswer] = useState('');
  const [feedback, setFeedback] = useState<{ correct: boolean | null; score: number | null; text: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: categories } = useQuery({
    queryKey: ['assessment-categories'], queryFn: platform.assessmentCategories,
  });
  const { data: history } = useQuery({ queryKey: ['attempts'], queryFn: platform.attempts });

  const loadNext = async (attemptId: string) => {
    const next = await platform.nextQuestion(attemptId);
    setAttempt(next.attempt);
    setQuestion(next.question);
    setAnswer('');
  };

  const start = useMutation({
    mutationFn: () => platform.startAttempt(category, 10),
    onSuccess: async (created) => {
      setFeedback(null);
      setNotice(null);
      await loadNext(created.id);
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not start assessment'),
  });

  const submit = useMutation({
    mutationFn: () => platform.answer(attempt!.id, question!.id, answer),
    onSuccess: async (result) => {
      const explanation = typeof result.feedback.explanation === 'string'
        ? result.feedback.explanation : '';
      // Correctness/score are withheld until the attempt completes, so
      // mid-attempt feedback cannot teach answers for a retake.
      const revealed = typeof result.score === 'number';
      setFeedback({
        correct: revealed ? result.correct : null,
        score: revealed ? result.score : null,
        text: explanation,
      });
      setAttempt(result.attempt);
      if (result.completed) {
        setQuestion(null);
        queryClient.invalidateQueries({ queryKey: ['attempts'] });
        queryClient.invalidateQueries({ queryKey: ['skill-gap'] });
        queryClient.invalidateQueries({ queryKey: ['my-skills'] });
      } else {
        await loadNext(attempt!.id);
      }
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Could not submit answer'),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Adaptive Assessments"
        subtitle="Difficulty adapts to your answers. Coding and SQL answers run in a sandbox against real test cases; results become assessment-verified skill evidence." />
      {notice && <Notice tone="error">{notice}</Notice>}

      {!attempt || attempt.status !== 'in_progress' ? (
        <section className="card">
          <h2 className="font-semibold">Start an assessment</h2>
          <div className="mt-4 flex flex-wrap items-end gap-4">
            <div className="min-w-0 sm:min-w-[240px]">
              <label className="label" htmlFor="assessment-category">Category</label>
              <select id="assessment-category" className="input" value={category}
                onChange={(e) => setCategory(e.target.value)}>
                {(categories?.categories ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <button className="btn-primary" disabled={start.isPending} onClick={() => start.mutate()}>
              {start.isPending ? 'Starting…' : 'Start 10-question assessment'}
            </button>
          </div>
          <p className="mt-3 text-sm text-slate-500">Timed at roughly three minutes per question. Questions you have not seen before are served first; repeat questions do not raise verified proficiency. At most 3 attempts per category per 24 hours.</p>
          {attempt?.status === 'completed' && (
            <div className="mt-5 rounded-2xl bg-teal-50 p-4 text-sm text-teal-900">
              <p className="font-semibold">
                {attempt.category} complete — score {attempt.score_percent}%
              </p>
              <p className="mt-1">
                {Object.keys(attempt.topic_scores).length > 0 ? (
                  <>Verified topic proficiency:{' '}
                  {Object.entries(attempt.topic_scores).map(([k, v]) => `${k} ${v}/10`).join(' · ')}</>
                ) : (
                  <>No new verified proficiency from this attempt: verified scores
                  require at least two previously unseen questions per skill, and
                  repeat questions do not raise verified proficiency.</>
                )}
              </p>
            </div>
          )}
        </section>
      ) : (
        <section className="card">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">{attempt.category} assessment</h2>
            <p className="text-sm text-slate-500">
              Question {attempt.answered + 1} of {attempt.total_questions} · Difficulty {attempt.current_difficulty}/5
            </p>
          </div>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar"
            aria-valuenow={attempt.answered} aria-valuemax={attempt.total_questions}
            aria-label="Assessment progress">
            <div className="h-full bg-indigo-600 transition-all"
              style={{ width: `${100 * attempt.answered / attempt.total_questions}%` }} />
          </div>
          {feedback && (
            <div className="mt-4">
              <Notice tone={feedback.correct ? 'success' : 'info'}>
                {feedback.score === null
                  ? 'Answer recorded. Scores and explanations are shown after the attempt is complete.'
                  : `${feedback.correct ? 'Correct' : 'Not quite'} (score ${feedback.score}). ${feedback.text}`}
              </Notice>
            </div>
          )}
          {question && (
            <form className="mt-5 space-y-4" onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
              <p className="text-sm font-medium text-slate-500">
                {question.skill} · {question.question_type.toUpperCase()} · Difficulty {question.difficulty}/5
              </p>
              <p className="whitespace-pre-wrap text-base font-medium">{question.prompt}</p>
              {question.question_type === 'mcq' ? (
                <fieldset className="space-y-2">
                  <legend className="sr-only">Choose an answer</legend>
                  {question.options.map((option) => (
                    <label key={option}
                      className="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 text-sm hover:border-indigo-300">
                      <input type="radio" name="mcq" value={option} required
                        checked={answer === option} onChange={() => setAnswer(option)} />
                      {option}
                    </label>
                  ))}
                </fieldset>
              ) : (
                <div>
                  <label className="label" htmlFor="answer">
                    {question.question_type === 'coding' ? 'Your code'
                      : question.question_type === 'sql' ? 'Your SQL query' : 'Your answer'}
                  </label>
                  <textarea id="answer" required rows={question.question_type === 'concept' || question.question_type === 'scenario' ? 7 : 10}
                    className={`input ${question.question_type === 'coding' || question.question_type === 'sql' ? 'font-mono' : ''}`}
                    placeholder={question.question_type === 'coding'
                      ? 'def solve(...):\n    ...'
                      : question.question_type === 'sql' ? 'SELECT ...' : 'Explain with examples and trade-offs…'}
                    value={answer} onChange={(e) => setAnswer(e.target.value)} />
                </div>
              )}
              <button className="btn-primary" disabled={submit.isPending || !answer.trim()}>
                {submit.isPending ? 'Evaluating…' : 'Submit answer'}
              </button>
            </form>
          )}
        </section>
      )}

      <section>
        <h2 className="mb-3 text-lg font-semibold">Assessment history</h2>
        {history && history.length === 0 && (
          <EmptyState title="No assessments yet">Your completed attempts and verified topic scores will appear here.</EmptyState>
        )}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {(history ?? []).map((item) => (
            <article key={item.id} className="card">
              <p className="font-semibold">{item.category}</p>
              <p className="mt-1 text-sm text-slate-500">
                {item.status} · {item.answered}/{item.total_questions} answered
                {item.score_percent !== null ? ` · Score ${item.score_percent}%` : ''}
              </p>
              {item.status === 'in_progress' && (
                <button className="btn-primary mt-3" onClick={async () => {
                  try { setFeedback(null); setNotice(null); await loadNext(item.id); }
                  catch (e) { setNotice(e instanceof Error ? e.message : 'Could not resume assessment'); }
                }}>Resume assessment</button>
              )}
              {Object.keys(item.topic_scores).length > 0 && (
                <p className="mt-2 text-sm text-slate-600">
                  {Object.entries(item.topic_scores).map(([k, v]) => `${k} ${v}/10`).join(' · ')}
                </p>
              )}
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
