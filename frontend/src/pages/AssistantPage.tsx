import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { platform } from '../api/platform';
import { EmptyState, Notice, PageHeader } from '../components/ui';

const SUGGESTIONS = [
  'What should I learn next?',
  'Which skills am I missing for my target role?',
  'Why is my verified coverage low?',
  'Which project should I build?',
  'How should I prepare for backend interviews?',
];

export default function AssistantPage() {
  const queryClient = useQueryClient();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [mentorQuestion, setMentorQuestion] = useState('');
  const [mentorHistory, setMentorHistory] = useState<string[]>([]);
  const [mentorAnswer, setMentorAnswer] = useState<any>(null);
  const askMentor = useMutation({
    mutationFn: (question: string) => platform.mentorAsk(question, mentorHistory),
    onSuccess: (result, question) => {
      setMentorAnswer(result);
      setMentorHistory((h) => [...h, question].slice(-6));
      setMentorQuestion('');
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Mentor unavailable'),
  });

  const { data: mentor, isLoading: mentorLoading, isError: mentorError } = useQuery({
    queryKey: ['mentor'], queryFn: platform.mentor,
  });
  const { data: conversations } = useQuery({
    queryKey: ['assistant-conversations'], queryFn: platform.conversations,
  });
  const { data: active } = useQuery({
    queryKey: ['conversation', activeId],
    queryFn: () => platform.conversation(activeId!),
    enabled: !!activeId,
  });

  const send = useMutation({
    mutationFn: async (text: string) => {
      let conversationId = activeId;
      if (!conversationId) {
        const created = await platform.createConversation();
        conversationId = created.id;
        setActiveId(created.id);
      }
      return platform.chat(conversationId, text);
    },
    onSuccess: () => {
      setMessage('');
      queryClient.invalidateQueries({ queryKey: ['assistant-conversations'] });
      queryClient.invalidateQueries({ queryKey: ['conversation', activeId] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : 'Assistant unavailable'),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="AI Career Assistant"
        subtitle="Answers are grounded in your own profile, assessments, gaps, roadmap and the career catalogue — with citations. Other students' data is never retrieved." />
      {notice && <Notice tone="error">{notice}</Notice>}
      <section className="card" aria-label="Career mentor plan">
        <h2 className="font-semibold">Career mentor — this week</h2>
        <p className="text-xs text-slate-500">Engine: local-deterministic-nlp (zero-cost, no external AI service). Verified facts, resume mentions and recommendations are labelled separately.</p>
        {mentorLoading && <p className="mt-2 text-sm text-slate-500">Loading your mentor plan…</p>}
        {mentorError && <p className="mt-2 text-sm text-red-600">Mentor plan unavailable right now.</p>}
        {mentor && (
          <div className="mt-3 space-y-2 text-sm">
            <p>Target role: <strong>{mentor.target_role}</strong> · Verified coverage: <strong>{mentor.verified_facts?.coverage_percent ?? 0}%</strong> (preparation indicator)</p>
            <ul className="list-disc pl-5">
              {(mentor.weekly_plan ?? []).map((item: any) => (
                <li key={item.day}><strong>{item.day}</strong> ({item.hours}h): {item.action}</li>
              ))}
            </ul>
            {(mentor.project_recommendations ?? []).length > 0 && (
              <p>Recommended projects: {mentor.project_recommendations.map((r: any) => r.title).join(', ')}</p>
            )}
          </div>
        )}
        <form className="mt-4 flex flex-wrap gap-3 border-t border-slate-100 pt-4"
          onSubmit={(e) => { e.preventDefault(); if (mentorQuestion.trim().length >= 2) askMentor.mutate(mentorQuestion.trim()); }}>
          <label className="sr-only" htmlFor="mentor-question">Ask your career mentor</label>
          <input id="mentor-question" className="input min-w-0 sm:min-w-[240px] flex-1"
            placeholder="Ask your mentor: what are my gaps, projects, weekly plan…"
            value={mentorQuestion} onChange={(e) => setMentorQuestion(e.target.value)} />
          <button className="btn-primary" disabled={askMentor.isPending || mentorQuestion.trim().length < 2}>
            {askMentor.isPending ? 'Asking…' : 'Ask mentor'}</button>
        </form>
        {askMentor.isError && <p className="mt-2 text-sm text-red-600" role="alert">Mentor could not answer right now. Please retry.</p>}
        {mentorAnswer && (
          <div className="mt-3 rounded-2xl bg-slate-50 px-4 py-3 text-sm" aria-live="polite">
            <p className="whitespace-pre-wrap">{mentorAnswer.answer}</p>
            {(mentorAnswer.citations ?? []).length > 0 && (
              <footer className="mt-3 border-t border-slate-200 pt-2 text-xs text-slate-500">
                <p className="font-semibold">Sources consulted</p>
                <p>Listed for transparency — not every sentence is tied to a specific source. Items marked “your record” are grounded in your data; recommendations are guidance, not verified facts.</p>
                <ul className="mt-1 space-y-0.5">
                  {mentorAnswer.citations.map((c: any) => (
                    <li key={c.index}>[{c.index}] {c.title}{c.personal ? ' (your record)' : ' (catalogue)'}</li>
                  ))}
                </ul>
              </footer>
            )}
            {mentorAnswer.note && <p className="mt-2 text-xs text-slate-500">{mentorAnswer.note}</p>}
          </div>
        )}
      </section>
      <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
        <aside className="card h-fit">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-semibold">Conversations</h2>
            <button className="btn-secondary !py-1.5" onClick={() => setActiveId(null)}>New</button>
          </div>
          <ul className="mt-3 space-y-1">
            {(conversations ?? []).map((conversation) => (
              <li key={conversation.id} className="flex items-center gap-1">
                <button type="button"
                  className={`min-w-0 flex-1 truncate rounded-xl px-3 py-2 text-left text-sm ${
                    activeId === conversation.id ? 'bg-indigo-50 font-medium text-indigo-700' : 'hover:bg-slate-100'}`}
                  onClick={() => setActiveId(conversation.id)}>
                  {conversation.title}
                </button>
                <button type="button" aria-label={`Delete conversation ${conversation.title}`}
                  className="rounded-lg px-2 py-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  onClick={async () => {
                    await platform.deleteConversation(conversation.id);
                    if (activeId === conversation.id) setActiveId(null);
                    queryClient.invalidateQueries({ queryKey: ['assistant-conversations'] });
                  }}>
                  ✕
                </button>
              </li>
            ))}
          </ul>
          {conversations && conversations.length === 0 && (
            <p className="mt-2 text-sm text-slate-500">No conversations yet.</p>
          )}
        </aside>

        <section className="card flex min-h-[520px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto">
            {!active && (
              <div>
                <EmptyState title="Ask about your career preparation">
                  Try one of these, or write your own question below.
                </EmptyState>
                <div className="mt-4 flex flex-wrap gap-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button key={suggestion} type="button"
                      className="rounded-full border border-slate-300 px-3.5 py-1.5 text-sm hover:border-indigo-400"
                      onClick={() => send.mutate(suggestion)}>
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {(active?.messages ?? []).map((entry) => (
              <article key={entry.id}
                className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm ${
                  entry.role === 'user'
                    ? 'ml-auto bg-indigo-600 text-white'
                    : 'bg-slate-50 text-slate-800'}`}>
                <p className="whitespace-pre-wrap">{entry.content}</p>
                {entry.citations.length > 0 && (
                  <footer className="mt-3 border-t border-slate-200 pt-2 text-xs text-slate-500">
                    <p className="font-semibold">Sources consulted</p>
                <p>Listed for transparency — not every sentence is tied to a specific source. Items marked “your record” are grounded in your data; recommendations are guidance, not verified facts.</p>
                    <ul className="mt-1 space-y-0.5">
                      {entry.citations.map((citation) => (
                        <li key={citation.index}>
                          [{citation.index}] {citation.title}
                          {citation.personal ? ' (your record)' : ' (catalogue)'}
                        </li>
                      ))}
                    </ul>
                  </footer>
                )}
              </article>
            ))}
            {send.isPending && <p className="text-sm text-slate-500">Retrieving your records and answering…</p>}
          </div>
          <form className="mt-5 flex gap-3 border-t border-slate-100 pt-4"
            onSubmit={(e) => { e.preventDefault(); if (message.trim()) send.mutate(message.trim()); }}>
            <label className="sr-only" htmlFor="assistant-message">Ask the career assistant</label>
            <input id="assistant-message" className="input flex-1"
              placeholder="Ask what to learn next, why a gap exists, or how to prepare…"
              value={message} onChange={(e) => setMessage(e.target.value)} />
            <button className="btn-primary" disabled={send.isPending || !message.trim()}>Send</button>
          </form>
        </section>
      </div>
    </div>
  );
}
