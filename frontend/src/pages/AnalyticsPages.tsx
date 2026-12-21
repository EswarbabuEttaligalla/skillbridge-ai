import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { downloadFile, platform } from '../api/platform';
import { institutionService } from '../api/services';
import { useAuth } from '../context/AuthContext';
import { Notice, PageHeader } from '../components/ui';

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
  const { data: overview } = useQuery({ queryKey: ['admin-overview'], queryFn: platform.adminOverview });
  const { data: users } = useQuery({ queryKey: ['admin-users'], queryFn: platform.adminUsers });
  const { data: audit } = useQuery({ queryKey: ['audit-logs'], queryFn: platform.auditLogs });
  const { data: config } = useQuery({ queryKey: ['admin-config'], queryFn: platform.adminConfig });

  return (
    <div className="space-y-6">
      <PageHeader title="Platform Administration"
        subtitle={`Signed in as ${user?.full_name}. System activity, users and non-secret configuration.`} />
      <section className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
        {Object.entries(overview ?? {}).map(([label, value]) => (
          <div key={label} className="card">
            <p className="text-sm font-medium capitalize text-slate-500">{label.replaceAll('_', ' ')}</p>
            <p className="mt-1 text-3xl font-bold">{value}</p>
          </div>
        ))}
      </section>
      <section className="grid gap-5 xl:grid-cols-2">
        <div className="card">
          <h2 className="font-semibold">Users ({users?.total ?? 0})</h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {(users?.items ?? []).slice(0, 15).map((entry: any) => (
              <li key={entry.id} className="flex justify-between gap-3 py-2.5">
                <span><strong>{entry.full_name}</strong><span className="block text-slate-500">{entry.email}</span></span>
                <span className="text-slate-500">{entry.role.replaceAll('_', ' ')}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="space-y-5">
          <div className="card">
            <h2 className="font-semibold">Configuration</h2>
            <dl className="mt-3 space-y-2 text-sm">
              {Object.entries(config ?? {}).map(([key, value]) => (
                <div key={key} className="flex justify-between gap-4">
                  <dt className="capitalize text-slate-500">{key.replaceAll('_', ' ')}</dt>
                  <dd className="font-medium">{String(value)}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="card">
            <h2 className="font-semibold">Recent audit activity</h2>
            <ul className="mt-3 space-y-2 text-sm text-slate-600">
              {(audit ?? []).slice(0, 15).map((entry: any) => (
                <li key={entry.id} className="flex justify-between gap-3">
                  <span>{entry.action}</span>
                  <span className="text-slate-400">
                    {entry.created_at ? new Date(entry.created_at).toLocaleString() : ''}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
