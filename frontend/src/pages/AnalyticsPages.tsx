import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { downloadFile, platform } from '../api/platform';
import { institutionService } from '../api/services';
import { useAuth } from '../context/AuthContext';
import { displayName } from '../utils/displayName';
import { EmptyState, Notice, PageHeader } from '../components/ui';

const COLOURS = ['#4f46e5', '#0d9488', '#f59e0b', '#ec4899', '#64748b', '#84cc16', '#06b6d4'];

export function AnalyticsPage() {
  const [departmentId, setDepartmentId] = useState('');
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const exportReport = (kind: 'csv' | 'pdf') =>
    downloadFile(
      `/analytics/report.${kind}${departmentId ? `?department_id=${departmentId}` : ''}`,
      `skillbridge-report.${kind}`,
    ).catch(() => setDownloadError('Export failed. Please try again.'));
  const { data: institutions } = useQuery({
    queryKey: ['institutions'], queryFn: institutionService.list,
  });
  const { data: departmentGroups } = useQuery({
    queryKey: ['analytics-departments', (institutions ?? []).map((i) => i.id).join(',')],
    queryFn: async () => (await Promise.all(
      (institutions ?? []).map((inst) => institutionService.departments(inst.id)))).flat(),
    enabled: !!institutions?.length,
  });
  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', departmentId],
    queryFn: () => platform.analytics(departmentId || undefined),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="College Placement Analytics"
        subtitle="Aggregated from real records in your institution only. Coverage is a preparation indicator, not an employment prediction."
        action={
          <div className="flex gap-2">
            <button className="btn-secondary" onClick={() => exportReport('csv')}>
              Export CSV
            </button>
            <button className="btn-primary" onClick={() => exportReport('pdf')}>
              Export PDF
            </button>
          </div>
        } />
      <div className="max-w-xs">
        <label className="label" htmlFor="analytics-dept">Department filter</label>
        <select id="analytics-dept" className="input" value={departmentId}
          onChange={(e) => setDepartmentId(e.target.value)}>
          <option value="">All departments</option>
          {(departmentGroups ?? []).map((d) => (
            <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
          ))}
        </select>
      </div>
      {downloadError && <Notice tone="error">{downloadError}</Notice>}
      {isLoading && <p className="text-slate-500">Aggregating institutional data…</p>}
      {error && <Notice tone="error">Could not load analytics.</Notice>}
      {data && (
        <>
          <section className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ['Enrolled students', data.total_students],
              ['Avg verified coverage', data.avg_verified_coverage_percent !== null ? `${data.avg_verified_coverage_percent}%` : '—'],
              ['Assessments completed', data.assessments.completed],
              ['Roadmap completion', `${data.roadmaps.completion_percent}%`],
              ['Interviews completed', data.interviews.completed],
              ['Avg assessment score', data.assessments.avg_score_percent !== null ? `${data.assessments.avg_score_percent}%` : '—'],
              ['Active roadmaps', data.roadmaps.active],
              ['Avg interview score', data.interviews.avg_score !== null ? `${data.interviews.avg_score}/10` : '—'],
            ].map(([label, value]) => (
              <div key={String(label)} className="card">
                <p className="text-sm font-medium text-slate-500">{label}</p>
                <p className="mt-1 text-3xl font-bold">{value}</p>
              </div>
            ))}
          </section>

          <section className="grid gap-5 xl:grid-cols-2">
            <div className="card">
              <h2 className="font-semibold">Career-role distribution</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={data.career_role_distribution} dataKey="students" nameKey="role"
                      outerRadius={95} label>
                      {data.career_role_distribution.map((_: unknown, i: number) => (
                        <Cell key={i} fill={COLOURS[i % COLOURS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <h2 className="font-semibold">Most common skill gaps</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.common_skill_gaps} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis type="category" dataKey="skill" width={120} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="students_with_gap" fill="#4f46e5" name="Students with gap" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-2 text-sm text-slate-500">
                Use this to target training: these are the skills most students still need to verify or improve.
              </p>
            </div>
          </section>

          <section className="card">
            <h2 className="font-semibold">Department comparison</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th scope="col" className="px-4 py-3 font-medium">Department</th>
                    <th scope="col" className="px-4 py-3 font-medium">Students</th>
                    <th scope="col" className="px-4 py-3 font-medium">Avg profile completeness</th>
                  </tr>
                </thead>
                <tbody>
                  {data.departments.map((dept: any) => (
                    <tr key={dept.department} className="border-t border-slate-100">
                      <td className="px-4 py-3 font-medium">{dept.department}</td>
                      <td className="px-4 py-3">{dept.students}</td>
                      <td className="px-4 py-3">{dept.avg_profile_completeness}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-sm text-slate-500">{data.note}</p>
          </section>
        </>
      )}
    </div>
  );
}

export function AdminPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState('overview');
  const [notice, setNotice] = useState<string | null>(null);
  const [requestStatus, setRequestStatus] = useState('pending');
  const [requestQ, setRequestQ] = useState('');
  const [requestPage, setRequestPage] = useState(0);
  const [expandedRequest, setExpandedRequest] = useState<string | null>(null);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [userQ, setUserQ] = useState('');
  const [suspendReasons, setSuspendReasons] = useState<Record<string, string>>({});
  const [reportStatus, setReportStatus] = useState('open');
  const [announcement, setAnnouncement] = useState({ title: '', body: '', audience: 'all' });
  const [announcementPage, setAnnouncementPage] = useState(0);
  const [careerRole, setCareerRole] = useState('');
  const [reqEdits, setReqEdits] = useState<Record<string, { proficiency: string; preferred: boolean; weight: string }>>({});
  const [newReq, setNewReq] = useState({ skill: '', proficiency: '5', preferred: false, weight: '1' });

  const overview = useQuery({ queryKey: ['admin-overview'], queryFn: platform.adminOverview });
  const product = useQuery({
    queryKey: ['admin-product-analytics'], queryFn: platform.productAnalytics, enabled: tab === 'overview',
  });
  const requests = useQuery({
    queryKey: ['admin-college-requests', requestStatus, requestQ, requestPage],
    queryFn: () => platform.adminCollegeRequests({
      status: requestStatus || undefined, q: requestQ, limit: 20, offset: requestPage * 20,
    }),
    enabled: tab === 'colleges',
  });
  const users = useQuery({
    queryKey: ['admin-users', userQ],
    queryFn: () => platform.adminUsers({ search: userQ || undefined, limit: 50 }),
    enabled: tab === 'users',
  });
  const reports = useQuery({
    queryKey: ['admin-reports', reportStatus],
    queryFn: () => platform.adminReports(reportStatus || undefined),
    enabled: tab === 'reports',
  });
  const events = useQuery({
    queryKey: ['admin-events'],
    queryFn: () => platform.adminEvents(),
    enabled: tab === 'events',
  });
  const system = useQuery({
    queryKey: ['admin-system'], queryFn: platform.adminSystem, enabled: tab === 'system',
  });
  const audit = useQuery({
    queryKey: ['audit-logs'], queryFn: () => platform.auditLogs({ limit: 50 }),
    enabled: tab === 'audit',
  });
  const adminAnnouncements = useQuery({
    queryKey: ['admin-announcements', announcementPage],
    queryFn: () => platform.adminAnnouncements({ limit: 20, offset: announcementPage * 20 }),
    enabled: tab === 'announcements',
  });
  const careers = useQuery({
    queryKey: ['careers'], queryFn: platform.careers, enabled: tab === 'careers',
  });
  const taxonomy = useQuery({
    queryKey: ['taxonomy'], queryFn: platform.taxonomy, enabled: tab === 'careers',
  });
  const config = useQuery({
    queryKey: ['admin-config'], queryFn: platform.adminConfig, enabled: tab === 'system',
  });

  const act = async (fn: () => Promise<unknown>, success: string) => {
    try {
      await fn();
      setNotice(success);
      queryClient.invalidateQueries();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : 'Action failed');
    }
  };

  const tabs: Array<[string, string]> = [
    ['overview', 'Overview'],
    ['colleges', `College requests${overview.data ? ` (${overview.data.pending_college_requests ?? 0} pending)` : ''}`],
    ['users', 'Users'],
    ['reports', `Reports${overview.data ? ` (${overview.data.open_reports ?? 0} open)` : ''}`],
    ['events', 'Events & opportunities'],
    ['announcements', 'Announcements'],
    ['careers', 'Career requirements'],
    ['system', 'System & email'],
    ['audit', 'Audit logs'],
  ];

  return (
    <div className="space-y-6">
      <PageHeader title="Platform Administration"
        subtitle={`Signed in as ${displayName(user)}. College approvals, users, moderation and system health.`} />
      {notice && <Notice>{notice}</Notice>}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Administration sections">
        {tabs.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
            className={tab === key ? 'btn-primary !py-1.5' : 'btn-secondary !py-1.5'}
            onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>

      {tab === 'overview' && (
        overview.isLoading ? <p className="text-slate-500">Loading platform overview…</p>
        : overview.error ? <Notice tone="error">Could not load the overview.</Notice>
        : (
          <div className="space-y-5">
          <section className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {Object.entries(overview.data ?? {}).map(([label, value]) => (
              <div key={label} className="card">
                <p className="text-sm font-medium capitalize text-slate-500">{label.replaceAll('_', ' ')}</p>
                <p className="mt-1 text-3xl font-bold">{value}</p>
              </div>
            ))}
          </section>
          <section className="card" aria-label="Product funnel">
            <h2 className="font-semibold">Student product funnel (aggregate only)</h2>
            <p className="mt-1 text-sm text-slate-500">
              Distinct students per stage from existing records. No personal data, scores or
              third-party tracking. {product.data?.privacy_note ?? ''}
            </p>
            {product.isLoading && <p className="mt-3 text-slate-500">Loading funnel…</p>}
            {product.error && <p role="alert" className="mt-3 text-sm text-red-700">Could not load product analytics.</p>}
            {product.data && (
              <>
                <ol className="mt-4 space-y-2">
                  {(product.data.funnel ?? []).map((f: any) => (
                    <li key={f.stage} className="flex flex-wrap items-center gap-3 text-sm">
                      <span className="w-52 capitalize">{String(f.stage).replaceAll('_', ' ')}</span>
                      <span className="h-2.5 min-w-24 flex-1 overflow-hidden rounded-full bg-slate-100">
                        <span className="block h-full bg-indigo-600" style={{ width: `${Math.min(100, f.percent_of_registered)}%` }} />
                      </span>
                      <span className="font-semibold">{f.students} ({f.percent_of_registered}%)</span>
                    </li>
                  ))}
                </ol>
                <p className="mt-4 text-sm text-slate-600">
                  Feature adoption (students): {Object.entries(product.data.feature_adoption_students ?? {})
                    .map(([k, v]) => `${k.replaceAll('_', ' ')} ${v}`).join(' · ')}
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  Activity retention proxy: {product.data.activity_retention_proxy?.active_7d} active 7d,{' '}
                  {product.data.activity_retention_proxy?.active_30d} active 30d.{' '}
                  {product.data.activity_retention_proxy?.note}
                </p>
              </>
            )}
          </section>
          </div>
        )
      )}

      {tab === 'colleges' && (
        <section className="card space-y-4">
          <h2 className="font-semibold">College requests ({requests.data?.total ?? 0})</h2>
          <p className="text-sm text-slate-500">
            Requests are reviewed by the SkillBridge AI Platform Administration team.
            Approving adds the college to the searchable directory; it does not verify
            the requesting student's affiliation.
          </p>
          <div className="flex flex-wrap gap-3">
            <select className="input max-w-[180px]" aria-label="Status filter" value={requestStatus}
              onChange={(e) => { setRequestStatus(e.target.value); setRequestPage(0); }}>
              <option value="pending">Pending review</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="">All statuses</option>
            </select>
            <input className="input max-w-xs" placeholder="Search name, city, university…"
              aria-label="Search college requests" value={requestQ}
              onChange={(e) => { setRequestQ(e.target.value); setRequestPage(0); }} />
          </div>
          {requests.isLoading ? <p className="text-slate-500">Loading requests…</p>
            : !requests.data?.items.length ? (
              <EmptyState title="No college requests here">Nothing matches this filter.</EmptyState>
            ) : (
              <ul className="divide-y divide-slate-100">
                {requests.data.items.map((r: any) => (
                  <li key={r.id} className="space-y-2 py-4 text-sm">
                    <p><strong>{r.name}</strong>
                      <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">
                        {r.status === 'pending' ? 'Pending review' : r.status}
                      </span></p>
                    <p className="text-slate-500">
                      {[r.university, r.city, r.state, r.country].filter(Boolean).join(' · ') || 'Location not provided'}
                      {r.website_url && <> · <a className="text-indigo-600" href={r.website_url} target="_blank" rel="noreferrer">{r.website_url}</a></>}
                    </p>
                    <p className="text-slate-500">
                      Requested by {r.requested_by_name ?? 'student'} ({r.requested_by_email ?? '—'})
                      {' '}on {new Date(r.created_at).toLocaleDateString()}
                      {r.reviewed_at && <> · reviewed {new Date(r.reviewed_at).toLocaleDateString()}</>}
                    </p>
                    {r.decision_reason && <p className="text-slate-600">Decision reason: {r.decision_reason}</p>}
                    <button type="button" className="text-sm font-semibold text-indigo-600"
                      aria-expanded={expandedRequest === r.id}
                      onClick={() => setExpandedRequest(expandedRequest === r.id ? null : r.id)}>
                      {expandedRequest === r.id ? 'Hide details' : 'View details'}
                    </button>
                    {expandedRequest === r.id && (
                      <dl className="grid gap-x-8 gap-y-1.5 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
                        {([
                          ['Institution type', r.institution_type ?? 'Not provided'],
                          ['University', r.university ?? 'Not provided'],
                          ['Location', [r.city, r.state, r.country].filter(Boolean).join(', ') || 'Not provided'],
                          ['Website', r.website_url ?? 'Not provided'],
                          ['Status', r.status],
                          ['Requested by', `${r.requested_by_name ?? 'student'} (${r.requested_by_email ?? '—'})`],
                          ['Requested on', new Date(r.created_at).toLocaleString()],
                          ['Reviewed by', r.reviewed_by_name ?? 'Not reviewed yet'],
                          ['Reviewed on', r.reviewed_at ? new Date(r.reviewed_at).toLocaleString() : '—'],
                          ['Directory institution ID', r.institution_id ?? 'Not created/linked yet'],
                          ['Decision reason', r.decision_reason ?? '—'],
                        ] as Array<[string, string]>).map(([label, value]) => (
                          <div key={label} className="flex justify-between gap-4">
                            <dt className="text-slate-500">{label}</dt>
                            <dd className="break-all text-right font-medium">{value}</dd>
                          </div>
                        ))}
                      </dl>
                    )}
                    {r.status === 'pending' && (
                      <div className="flex flex-wrap items-center gap-2">
                        <button type="button" className="btn-primary !py-1.5"
                          onClick={() => act(() => platform.decideCollegeRequest(r.id, true), `${r.name} approved and added to the directory.`)}>
                          Approve
                        </button>
                        <input className="input max-w-sm" placeholder="Rejection reason (required)"
                          aria-label={`Rejection reason for ${r.name}`}
                          value={rejectReasons[r.id] ?? ''}
                          onChange={(e) => setRejectReasons({ ...rejectReasons, [r.id]: e.target.value })} />
                        <button type="button" className="btn-secondary !py-1.5"
                          disabled={!(rejectReasons[r.id] ?? '').trim()}
                          onClick={() => act(
                            () => platform.decideCollegeRequest(r.id, false, rejectReasons[r.id]),
                            `${r.name} rejected; the student was notified with your reason.`)}>
                          Reject
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
        </section>
      )}

      {tab === 'colleges' && (requests.data?.total ?? 0) > 20 && (
        <nav className="flex items-center justify-between text-sm" aria-label="College request pages">
          <button type="button" className="btn-secondary !py-1.5" disabled={requestPage === 0}
            onClick={() => setRequestPage((p) => Math.max(0, p - 1))}>Previous</button>
          <span className="text-slate-500">
            Showing {requestPage * 20 + 1}–{Math.min(requestPage * 20 + (requests.data?.items.length ?? 0), requests.data?.total ?? 0)}
            {' '}of {requests.data?.total} · Page {requestPage + 1} of {Math.ceil((requests.data?.total ?? 0) / 20)}
          </span>
          <button type="button" className="btn-secondary !py-1.5"
            disabled={(requestPage + 1) * 20 >= (requests.data?.total ?? 0)}
            onClick={() => setRequestPage((p) => p + 1)}>Next</button>
        </nav>
      )}

      {tab === 'users' && (
        <section className="card space-y-4">
          <h2 className="font-semibold">Users ({users.data?.total ?? 0})</h2>
          <input className="input max-w-sm" placeholder="Search name or email…"
            aria-label="Search users" value={userQ} onChange={(e) => setUserQ(e.target.value)} />
          {users.isLoading ? <p className="text-slate-500">Loading users…</p>
            : !users.data?.items.length ? <EmptyState title="No users found">Try another search.</EmptyState>
            : (
              <ul className="divide-y divide-slate-100 text-sm">
                {users.data.items.map((entry: any) => (
                  <li key={entry.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                    <span>
                      <strong>{entry.full_name}</strong>
                      <span className="block text-slate-500">{entry.email}</span>
                      <span className="text-xs text-slate-400">
                        {entry.role.replaceAll('_', ' ')} · {entry.is_active ? 'active' : 'suspended'}
                        {' '}· {entry.is_email_verified ? 'email verified' : 'email unverified'}
                      </span>
                    </span>
                    {entry.is_active ? (
                      <span className="flex items-center gap-2">
                        <input className="input max-w-[200px]" placeholder="Suspension reason"
                          aria-label={`Suspension reason for ${entry.full_name}`}
                          value={suspendReasons[entry.id] ?? ''}
                          onChange={(e) => setSuspendReasons({ ...suspendReasons, [entry.id]: e.target.value })} />
                        <button type="button" className="btn-secondary !py-1.5"
                          disabled={!(suspendReasons[entry.id] ?? '').trim()}
                          onClick={() => act(
                            () => platform.setUserStatus(entry.id, false, suspendReasons[entry.id]),
                            `${entry.full_name} suspended.`)}>
                          Suspend
                        </button>
                      </span>
                    ) : (
                      <button type="button" className="btn-primary !py-1.5"
                        onClick={() => act(() => platform.setUserStatus(entry.id, true), `${entry.full_name} reactivated.`)}>
                        Reactivate
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
        </section>
      )}

      {tab === 'reports' && (
        <section className="card space-y-4">
          <h2 className="font-semibold">Abuse reports ({reports.data?.total ?? 0})</h2>
          <select className="input max-w-[180px]" aria-label="Report status" value={reportStatus}
            onChange={(e) => setReportStatus(e.target.value)}>
            <option value="open">Open</option>
            <option value="reviewed">Reviewed</option>
            <option value="actioned">Actioned</option>
            <option value="dismissed">Dismissed</option>
            <option value="">All</option>
          </select>
          {reports.isLoading ? <p className="text-slate-500">Loading reports…</p>
            : !reports.data?.items.length ? <EmptyState title="No reports here">Nothing matches this filter.</EmptyState>
            : (
              <ul className="divide-y divide-slate-100 text-sm">
                {reports.data.items.map((r: any) => (
                  <li key={r.id} className="space-y-2 py-3">
                    <p><strong className="capitalize">{r.target_type}</strong> reported by {r.reporter_name ?? 'user'}
                      <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">{r.status}</span></p>
                    <p className="text-slate-600">{r.reason}</p>
                    {r.resolution_note && <p className="text-slate-500">Resolution: {r.resolution_note}</p>}
                    {r.status === 'open' && (
                      <div className="flex flex-wrap gap-2">
                        {(['actioned', 'reviewed', 'dismissed'] as const).map((s) => (
                          <button key={s} type="button" className="btn-secondary !py-1.5 capitalize"
                            onClick={() => act(() => platform.decideReport(r.id, s), `Report marked ${s}; reporter notified.`)}>
                            Mark {s}
                          </button>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
        </section>
      )}

      {tab === 'events' && (
        <section className="card space-y-4">
          <h2 className="font-semibold">Events & opportunities ({events.data?.total ?? 0})</h2>
          <p className="text-sm text-slate-500">
            Community listings are user-submitted. Verify only listings you have confirmed
            are official; remove listings that break the rules.
          </p>
          {events.isLoading ? <p className="text-slate-500">Loading events…</p>
            : !events.data?.items.length ? <EmptyState title="No listings yet">No events have been published.</EmptyState>
            : (
              <ul className="divide-y divide-slate-100 text-sm">
                {events.data.items.map((e: any) => (
                  <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                    <span>
                      <strong>{e.title}</strong>
                      <span className="block text-slate-500">
                        {e.category} · {e.verification_status} · {new Date(e.starts_at).toLocaleDateString()}
                      </span>
                    </span>
                    <span className="flex gap-2">
                      {e.verification_status !== 'official' && (
                        <button type="button" className="btn-primary !py-1.5"
                          onClick={() => act(() => platform.verifyEvent(e.id), 'Listing verified as official.')}>
                          Verify official
                        </button>
                      )}
                      <button type="button" className="btn-secondary !py-1.5"
                        onClick={() => act(() => platform.removeEvent(e.id), 'Listing removed; organiser notified.')}>
                        Remove
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
        </section>
      )}

      {tab === 'announcements' && (
        <section className="card max-w-2xl space-y-3">
          <h2 className="font-semibold">Publish announcement</h2>
          <p className="text-sm text-slate-500">Delivered as an in-app notification to the selected audience.</p>
          <input className="input" placeholder="Title" aria-label="Announcement title"
            value={announcement.title}
            onChange={(e) => setAnnouncement({ ...announcement, title: e.target.value })} />
          <textarea className="input" placeholder="Message" aria-label="Announcement message" rows={4}
            value={announcement.body}
            onChange={(e) => setAnnouncement({ ...announcement, body: e.target.value })} />
          <select className="input max-w-[200px]" aria-label="Audience" value={announcement.audience}
            onChange={(e) => setAnnouncement({ ...announcement, audience: e.target.value })}>
            <option value="all">Everyone</option>
            <option value="students">Students</option>
            <option value="staff">Staff</option>
          </select>
          <button type="button" className="btn-primary"
            disabled={announcement.title.trim().length < 3 || announcement.body.trim().length < 3}
            onClick={() => act(async () => {
              await platform.createAnnouncement(announcement);
              setAnnouncement({ title: '', body: '', audience: 'all' });
            }, 'Announcement published.')}>
            Publish
          </button>
        </section>
      )}

      {tab === 'announcements' && (
        <section className="card max-w-3xl space-y-3">
          <h2 className="font-semibold">All announcements ({adminAnnouncements.data?.total ?? 0})</h2>
          <p className="text-sm text-slate-500">
            Includes deactivated announcements and every audience. Deactivating hides an
            announcement from students and staff; notifications already sent remain.
          </p>
          {adminAnnouncements.isLoading ? <p className="text-slate-500">Loading announcements…</p>
            : !adminAnnouncements.data?.items.length ? (
              <EmptyState title="No announcements yet">Publish the first one above.</EmptyState>
            ) : (
              <ul className="divide-y divide-slate-100 text-sm">
                {adminAnnouncements.data.items.map((a) => (
                  <li key={a.id} className="space-y-1 py-3">
                    <p><strong>{a.title}</strong>
                      <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">
                        {a.is_active ? 'Active' : 'Deactivated'}
                      </span>
                      <span className="ml-2 text-xs text-slate-400">
                        Audience: {a.audience} · {new Date(a.created_at).toLocaleDateString()}
                      </span></p>
                    <p className="whitespace-pre-wrap text-slate-600">{a.body}</p>
                    {a.is_active && (
                      <button type="button" className="btn-secondary !py-1.5 !text-red-600"
                        onClick={() => {
                          if (window.confirm(`Deactivate "${a.title}"? It will no longer be shown.`)) {
                            act(() => platform.deactivateAnnouncement(a.id), 'Announcement deactivated.');
                          }
                        }}>
                        Deactivate
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          {(adminAnnouncements.data?.total ?? 0) > 20 && (
            <nav className="flex items-center justify-between text-sm" aria-label="Announcement pages">
              <button type="button" className="btn-secondary !py-1.5" disabled={announcementPage === 0}
                onClick={() => setAnnouncementPage((p) => Math.max(0, p - 1))}>Previous</button>
              <span className="text-slate-500">
                Page {announcementPage + 1} of {Math.ceil((adminAnnouncements.data?.total ?? 0) / 20)}
              </span>
              <button type="button" className="btn-secondary !py-1.5"
                disabled={(announcementPage + 1) * 20 >= (adminAnnouncements.data?.total ?? 0)}
                onClick={() => setAnnouncementPage((p) => p + 1)}>Next</button>
            </nav>
          )}
        </section>
      )}

      {tab === 'careers' && (() => {
        const role = (careers.data ?? []).find((c) => c.name === careerRole) ?? careers.data?.[0];
        const skillNames = (taxonomy.data ?? []).flatMap((g) => g.skills.map((sk) => sk.name));
        const editFor = (r: { skill: string; required_proficiency: number; is_preferred: boolean; weight?: number }) =>
          reqEdits[r.skill] ?? {
            proficiency: String(r.required_proficiency),
            preferred: r.is_preferred,
            weight: String(r.weight ?? 1),
          };
        const saveReq = (skill: string, proficiency: string, preferred: boolean, weight: string) => {
          const prof = Number(proficiency);
          const w = Number(weight);
          if (!role || !(prof >= 1 && prof <= 10) || !(w > 0 && w <= 3)) {
            setNotice('Proficiency must be 1–10 and weight must be above 0 and at most 3.');
            return;
          }
          act(
            () => platform.updateCareerRequirement(role.name, {
              skill, required_proficiency: prof, is_preferred: preferred, weight: w,
            }),
            `${skill} requirement updated for ${role.name}. Student skill gaps use the new values immediately.`,
          );
        };
        return (
          <section className="card space-y-4">
            <h2 className="font-semibold">Career role skill requirements</h2>
            <p className="text-sm text-slate-500">
              Required proficiency is on the 0–10 verified scale (gap = required − verified).
              Preferred skills and weights affect priority ordering, never verified proficiency.
            </p>
            {careers.isLoading ? <p className="text-slate-500">Loading career roles…</p>
              : careers.error ? <Notice tone="error">Could not load career roles.</Notice>
              : role && (
                <>
                  <div>
                    <label className="label" htmlFor="career-role">Career role</label>
                    <select id="career-role" className="input max-w-md" value={role.name}
                      onChange={(e) => { setCareerRole(e.target.value); setReqEdits({}); }}>
                      {(careers.data ?? []).map((c) => (
                        <option key={c.id} value={c.name}>{c.name}</option>
                      ))}
                    </select>
                  </div>
                  <ul className="divide-y divide-slate-100 text-sm">
                    {role.requirements.map((r) => {
                      const edit = editFor(r);
                      return (
                        <li key={r.skill} className="flex flex-wrap items-center gap-3 py-2.5">
                          <span className="min-w-[160px] font-medium">{r.skill}</span>
                          <label className="flex items-center gap-1.5 text-slate-500">
                            Required
                            <input type="number" min={1} max={10} step={0.5} className="input !w-20 !py-1"
                              aria-label={`Required proficiency for ${r.skill}`}
                              value={edit.proficiency}
                              onChange={(e) => setReqEdits({ ...reqEdits, [r.skill]: { ...edit, proficiency: e.target.value } })} />
                          </label>
                          <label className="flex items-center gap-1.5 text-slate-500">
                            Weight
                            <input type="number" min={0.1} max={3} step={0.1} className="input !w-20 !py-1"
                              aria-label={`Weight for ${r.skill}`}
                              value={edit.weight}
                              onChange={(e) => setReqEdits({ ...reqEdits, [r.skill]: { ...edit, weight: e.target.value } })} />
                          </label>
                          <label className="flex items-center gap-1.5 text-slate-500">
                            <input type="checkbox" checked={edit.preferred}
                              aria-label={`Preferred ${r.skill}`}
                              onChange={(e) => setReqEdits({ ...reqEdits, [r.skill]: { ...edit, preferred: e.target.checked } })} />
                            Preferred
                          </label>
                          <button type="button" className="btn-secondary !py-1.5"
                            onClick={() => saveReq(r.skill, edit.proficiency, edit.preferred, edit.weight)}>
                            Save
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <form className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-4"
                    onSubmit={(e) => {
                      e.preventDefault();
                      saveReq(newReq.skill.trim(), newReq.proficiency, newReq.preferred, newReq.weight);
                    }}>
                    <div>
                      <label className="label" htmlFor="new-req-skill">Add skill requirement</label>
                      <input id="new-req-skill" className="input" list="skill-taxonomy"
                        placeholder="Skill name (from taxonomy)" required value={newReq.skill}
                        onChange={(e) => setNewReq({ ...newReq, skill: e.target.value })} />
                      <datalist id="skill-taxonomy">
                        {skillNames.map((name) => <option key={name} value={name} />)}
                      </datalist>
                    </div>
                    <label className="flex items-center gap-1.5 text-sm text-slate-500">
                      Required
                      <input type="number" min={1} max={10} step={0.5} className="input !w-20"
                        aria-label="New requirement proficiency" value={newReq.proficiency}
                        onChange={(e) => setNewReq({ ...newReq, proficiency: e.target.value })} />
                    </label>
                    <label className="flex items-center gap-1.5 text-sm text-slate-500">
                      <input type="checkbox" checked={newReq.preferred}
                        onChange={(e) => setNewReq({ ...newReq, preferred: e.target.checked })} />
                      Preferred
                    </label>
                    <button type="submit" className="btn-primary">Add requirement</button>
                  </form>
                </>
              )}
          </section>
        );
      })()}

      {tab === 'system' && (
        <section className="grid gap-5 xl:grid-cols-2">
          <div className="card">
            <h2 className="font-semibold">System & email delivery</h2>
            {system.isLoading ? <p className="mt-2 text-slate-500">Loading…</p> : (
              <dl className="mt-3 space-y-2 text-sm">
                {([
                  ['Email provider', system.data?.email_provider ?? '—'],
                  ['SMTP configured', system.data?.smtp_configured ? 'Yes' : 'No'],
                  ['Emails sent (7 days)', system.data?.email_sent_7d ?? 0],
                  ['Emails failed (7 days)', system.data?.email_failed_7d ?? 0],
                  ['Console emails (7 days)', system.data?.email_console_7d ?? 0],
                  ['Last successful delivery', system.data?.last_email_sent_at
                    ? new Date(system.data.last_email_sent_at).toLocaleString() : 'None recorded'],
                  ['Storage backend', system.data?.storage_backend ?? '—'],
                  ['Rate-limit backend', system.data?.rate_limit_backend ?? '—'],
                  ['Background worker (Celery)', system.data?.celery_enabled ? 'Enabled' : 'Disabled'],
                  ['Sandbox mode', system.data?.sandbox_mode ?? '—'],
                  ['Pending college requests', system.data?.pending_college_requests ?? 0],
                  ['Open reports', system.data?.open_reports ?? 0],
                ] as Array<[string, string | number]>).map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-4">
                    <dt className="text-slate-500">{label}</dt>
                    <dd className="font-medium">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
            {!!system.data?.recent_email_failures?.length && (
              <div className="mt-4">
                <h3 className="text-sm font-semibold">Recent email failures</h3>
                <ul className="mt-2 space-y-1 text-sm text-slate-600">
                  {system.data.recent_email_failures.map((f: any, i: number) => (
                    <li key={i}>{f.kind} → {f.recipient} ({f.error_type})</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          <div className="card">
            <h2 className="font-semibold">AI engine & configuration</h2>
            <dl className="mt-3 space-y-2 text-sm">
              {([
                ['AI engine', config.data?.ai_engine ?? 'local-deterministic-nlp'],
                ['External AI calls', config.data?.external_ai_calls ? 'Yes' : 'No — zero-cost local engine'],
                ['Embedding engine', config.data?.embedding_provider ?? 'local-tfidf'],
                ['Environment', config.data?.environment ?? '—'],
                ['Database', config.data?.database ?? '—'],
                ['Email provider', config.data?.email_provider ?? '—'],
              ] as Array<[string, string]>).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4">
                  <dt className="text-slate-500">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-3 text-sm text-slate-500">
              All AI features run on the local deterministic engine. No external
              AI provider or model is used.
            </p>
          </div>
        </section>
      )}

      {tab === 'audit' && (
        <section className="card">
          <h2 className="font-semibold">Audit logs ({audit.data?.total ?? 0})</h2>
          {audit.isLoading ? <p className="mt-2 text-slate-500">Loading audit logs…</p>
            : !audit.data?.items.length ? <EmptyState title="No audit entries">No administrative activity recorded yet.</EmptyState>
            : (
              <ul className="mt-3 divide-y divide-slate-100 text-sm">
                {audit.data.items.map((entry: any) => (
                  <li key={entry.id} className="flex flex-wrap justify-between gap-3 py-2.5">
                    <span>
                      <strong>{entry.action}</strong>
                      <span className="block text-slate-500">
                        {entry.actor_name ?? 'system'} · target {entry.target ?? '—'}
                      </span>
                    </span>
                    <span className="text-slate-400">
                      {entry.created_at ? new Date(entry.created_at).toLocaleString() : ''}
                    </span>
                  </li>
                ))}
              </ul>
            )}
        </section>
      )}
    </div>
  );
}
