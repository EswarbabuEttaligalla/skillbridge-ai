import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { downloadFile, platform, uploadResume, type Comparison, type Resume } from '../api/platform';
import { EmptyState, Notice, PageHeader } from '../components/ui';

export default function ResumePage() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [jdForm, setJdForm] = useState({ title: '', company: '', raw_text: '' });
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [compareJdId, setCompareJdId] = useState('');

  const { data: resumes, isLoading, isError: resumesError } = useQuery({ queryKey: ['resumes'], queryFn: platform.resumes });
  const { data: jds } = useQuery({ queryKey: ['job-descriptions'], queryFn: platform.jobDescriptions });
  const active = resumes?.find((r) => r.id === selectedId) ?? resumes?.find((r) => r.is_active) ?? resumes?.[0];
  const { data: detail } = useQuery({
    queryKey: ['resume', active?.id],
    queryFn: () => platform.resume(active!.id),
    enabled: !!active,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['resumes'] });
    queryClient.invalidateQueries({ queryKey: ['job-descriptions'] });
  };
  const fail = (e: unknown) =>
    setNotice({ tone: 'error', text: e instanceof Error ? e.message : 'Something went wrong' });

  const upload = useMutation({
    mutationFn: uploadResume,
    onSuccess: (resume: Resume) => {
      setSelectedId(resume.id);
      setNotice({ tone: 'success', text: resume.status === 'processed'
        ? 'Resume processed and analysed.' : `Resume uploaded with status: ${resume.status}.` });
      invalidate();
    },
    onError: fail,
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Resume Intelligence"
        subtitle="Upload a PDF or DOCX resume for structured extraction and evidence-based analysis. Skills found here are resume-mentioned only — assessments verify proficiency." />
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}

      <section className="card">
        <h2 className="font-semibold">Upload resume</h2>
        <p className="mt-1 text-sm text-slate-500">PDF or DOCX, up to 5 MB. Stored privately; only you can download it.</p>
        <label className="btn-primary mt-4 cursor-pointer">
          {upload.isPending ? 'Processing…' : 'Choose resume file'}
          <input type="file" accept=".pdf,.docx" className="sr-only" disabled={upload.isPending}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ''; }} />
        </label>
      </section>

      {isLoading && <p className="text-slate-500">Loading resumes…</p>}
      {resumesError && <Notice tone="error">Could not load your resumes. Please refresh or try again shortly.</Notice>}
      {resumes && resumes.length === 0 && (
        <EmptyState title="No resumes yet">Upload your first resume to see extraction, quality checks and skill evidence.</EmptyState>
      )}

      {resumes && resumes.length > 0 && (
        <section className="card">
          <h2 className="font-semibold">Your resumes</h2>
          <ul className="mt-3 divide-y divide-slate-100">
            {resumes.map((resume) => (
              <li key={resume.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <button type="button" className="text-left" onClick={() => setSelectedId(resume.id)}>
                  <span className="font-medium">{resume.filename}</span>
                  {resume.is_active && <span className="ml-2 rounded-full bg-teal-50 px-2 py-0.5 text-xs font-semibold text-teal-700">Active</span>}
                  <span className="block text-slate-500">
                    Status: {resume.status}
                    {resume.quality_score !== null ? ` · Quality checks: ${resume.quality_score}%` : ''}
                    {resume.error ? ` · ${resume.error}` : ''}
                  </span>
                </button>
                <div className="flex flex-wrap gap-2">
                  {!resume.is_active && (
                    <button className="btn-secondary !py-1.5" onClick={async () => { await platform.activateResume(resume.id); invalidate(); }}>Make active</button>
                  )}
                  <button className="btn-secondary !py-1.5"
                    onClick={() => downloadFile(`/resumes/${resume.id}/download`, resume.filename).catch(fail)}>Download</button>
                  <button className="btn-secondary !py-1.5"
                    onClick={async () => { await platform.reprocessResume(resume.id); invalidate(); queryClient.invalidateQueries({ queryKey: ['resume', resume.id] }); }}>Reprocess</button>
                  <button className="btn-secondary !py-1.5 !text-red-600"
                    onClick={async () => { await platform.deleteResume(resume.id); setSelectedId(null); invalidate(); }}>Delete</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {detail && !(detail.analysis && Array.isArray(detail.analysis.checks)) && (
        <section className="card" role="status">
          <h2 className="font-semibold">Resume status: {detail.status}</h2>
          <p className="mt-1 text-sm text-slate-500">
            {detail.error ?? 'Analysis is not available for this resume yet. Try Reprocess, or upload a text-based PDF/DOCX.'}
          </p>
        </section>
      )}

      {detail?.analysis && Array.isArray(detail.analysis.checks) && (
        <section className="grid gap-5 lg:grid-cols-2">
          <div className="card">
            <h2 className="font-semibold">Quality analysis — {detail.analysis.quality_score}% of checks passed</h2>
            <p className="mt-1 text-sm text-slate-500">{detail.analysis.score_meaning}</p>
            <ul className="mt-4 space-y-2.5 text-sm">
              {detail.analysis.checks.map((check) => (
                <li key={check.check} className="flex gap-2.5">
                  <span aria-hidden="true">{check.passed ? '✅' : '⚠️'}</span>
                  <span><strong>{check.check}:</strong> {check.detail}
                    {!check.passed && <span className="block text-slate-500">{check.suggestion}</span>}
                  </span>
                </li>
              ))}
            </ul>
            {(detail.analysis.vague_statements ?? []).length > 0 && (
              <div className="mt-4">
                <h3 className="font-medium">Vague statements to strengthen</h3>
                <ul className="mt-1 list-disc pl-5 text-sm text-slate-600">
                  {(detail.analysis.vague_statements ?? []).map((v) => <li key={v}>{v}</li>)}
                </ul>
              </div>
            )}
          </div>
          <div className="card">
            <h2 className="font-semibold">Skills mentioned (evidence, not verified)</h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {(detail.skills_mentioned ?? []).map((skill) => (
                <span key={skill} className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-medium text-indigo-700">{skill}</span>
              ))}
              {(detail.skills_mentioned ?? []).length === 0 && <p className="text-sm text-slate-500">No recognised skills found.</p>}
            </div>
            <p className="mt-3 text-sm text-slate-500">{detail.analysis.note}</p>
            <h3 className="mt-5 font-medium">Extracted sections</h3>
            <p className="mt-1 text-sm text-slate-600">
              {((detail.extraction?.sections_present as string[]) ?? []).join(', ') || 'None detected'}
            </p>
          </div>
        </section>
      )}

      <section className="grid gap-5 lg:grid-cols-2">
        <form className="card space-y-4" onSubmit={async (e) => {
          e.preventDefault();
          try {
            await platform.createJobDescription({
              title: jdForm.title, company: jdForm.company || undefined, raw_text: jdForm.raw_text,
            });
            setJdForm({ title: '', company: '', raw_text: '' });
            setNotice({ tone: 'success', text: 'Job description saved and parsed.' });
            invalidate();
          } catch (err) { fail(err); }
        }}>
          <h2 className="font-semibold">Add a job description</h2>
          <div>
            <label className="label" htmlFor="jd-title">Job title</label>
            <input id="jd-title" required className="input" value={jdForm.title}
              onChange={(e) => setJdForm({ ...jdForm, title: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="jd-company">Company (optional)</label>
            <input id="jd-company" className="input" value={jdForm.company}
              onChange={(e) => setJdForm({ ...jdForm, company: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="jd-text">Job description text</label>
            <textarea id="jd-text" required rows={7} minLength={50} className="input"
              placeholder="Paste the full job description…"
              value={jdForm.raw_text} onChange={(e) => setJdForm({ ...jdForm, raw_text: e.target.value })} />
          </div>
          <button className="btn-primary">Save job description</button>
        </form>

        <div className="card">
          <h2 className="font-semibold">Compare resume to a job</h2>
          {(jds ?? []).length === 0
            ? <p className="mt-2 text-sm text-slate-500">Save a job description first, then compare your active resume against it.</p>
            : (
              <div className="mt-4 space-y-4">
                <div>
                  <label className="label" htmlFor="compare-jd">Job description</label>
                  <select id="compare-jd" className="input" value={compareJdId}
                    onChange={(e) => setCompareJdId(e.target.value)}>
                    <option value="">Select a job</option>
                    {(jds ?? []).map((jd) => (
                      <option key={jd.id} value={jd.id}>{jd.title}{jd.company ? ` · ${jd.company}` : ''}</option>
                    ))}
                  </select>
                </div>
                <button className="btn-primary" disabled={!active || !compareJdId}
                  onClick={async () => {
                    try { setComparison(await platform.compare(active!.id, compareJdId)); }
                    catch (err) { fail(err); }
                  }}>
                  Compare active resume
                </button>
                {(jds ?? []).map((jd) => (
                  <div key={jd.id} className="flex items-start justify-between gap-3 border-t border-slate-100 pt-3 text-sm">
                    <div>
                      <p className="font-medium">{jd.title}</p>
                      <p className="text-slate-500">Required: {(jd.parsed?.required_skills ?? []).join(', ') || '—'}</p>
                      <p className="text-slate-500">Preferred: {(jd.parsed?.preferred_skills ?? []).join(', ') || '—'}</p>
                    </div>
                    <button className="btn-secondary !py-1.5 !text-red-600"
                      onClick={async () => { await platform.deleteJobDescription(jd.id); invalidate(); }}>Delete</button>
                  </div>
                ))}
              </div>
            )}
          {comparison && (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <p className="text-2xl font-bold">{comparison.report.required_skill_coverage_percent}%</p>
              <p className="text-sm text-slate-500">Required-skill coverage evidenced in your resume. {comparison.report.note}</p>
              <p className="mt-3 text-sm"><strong>Matched:</strong> {(comparison.report.matched_required_skills ?? []).join(', ') || 'None'}</p>
              <p className="mt-1 text-sm"><strong>Missing:</strong> {(comparison.report.missing_required_skills ?? []).join(', ') || 'None'}</p>
              {comparison.report.semantic_required_coverage_percent !== undefined && (
                <div className="mt-4">
                  <p className="text-sm"><strong>Semantic coverage:</strong>{' '}
                    {comparison.report.semantic_required_coverage_percent}% required,{' '}
                    {comparison.report.semantic_preferred_coverage_percent}% preferred
                    {' '}({comparison.report.engine}). {comparison.report.semantic_note}</p>
                  <ul className="mt-2 space-y-2 text-sm text-slate-600">
                    {(comparison.report.match_explanations ?? []).map((m) => (
                      <li key={`${m.kind}-${m.skill}`} className="border-l-2 border-slate-200 pl-3">
                        <strong>{m.skill}</strong> ({m.kind}, {m.match_type.replace('_', ' ')},
                        {' '}{Math.round(m.strength * 100)}%): {m.explanation}
                        {m.evidence && <span className="block text-slate-500">Evidence{m.section ? ` (${m.section})` : ''}: “{m.evidence}”</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-600">
                {(comparison.report.suggestions ?? []).map((s) => <li key={s}>{s}</li>)}
              </ul>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
