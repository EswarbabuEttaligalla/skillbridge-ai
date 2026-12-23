import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { institutionService, profileService, studentService } from '../api/services';
import { eco } from '../api/ecosystem';
import { useAuth } from '../context/AuthContext';
import { EmptyState, Modal, Notice, PageHeader } from '../components/ui';
import type { Department, Institution } from '../types';

const PAGE_SIZE = 20;

export function StudentsPage() {
  const [search, setSearch] = useState('');
  const [departmentId, setDepartmentId] = useState('');
  const [page, setPage] = useState(0);

  const { data: institutions } = useQuery({
    queryKey: ['institutions'],
    queryFn: institutionService.list,
  });
  const { data: departmentGroups } = useQuery({
    queryKey: ['all-departments', (institutions ?? []).map((i) => i.id).join(',')],
    queryFn: async () => {
      const groups = await Promise.all(
        (institutions ?? []).map((inst) => institutionService.departments(inst.id)),
      );
      return groups.flat();
    },
    enabled: !!institutions?.length,
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ['students', search, departmentId, page],
    queryFn: () => studentService.list({
      search: search || undefined,
      departmentId: departmentId || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
  });
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="space-y-6">
      <PageHeader title="Students"
        subtitle="Only students from your institution are shown. Access is enforced by the API, not just this page." />
      <div className="flex flex-wrap gap-3">
        <input className="input max-w-md flex-1" placeholder="Search by name or email" value={search}
          aria-label="Search students"
          onChange={(e) => { setSearch(e.target.value); setPage(0); }} />
        <label className="sr-only" htmlFor="dept-filter">Filter by department</label>
        <select id="dept-filter" className="input max-w-xs" value={departmentId}
          onChange={(e) => { setDepartmentId(e.target.value); setPage(0); }}>
          <option value="">All departments</option>
          {(departmentGroups ?? []).map((d: Department) => (
            <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
          ))}
        </select>
      </div>

      {isLoading && <p className="text-slate-500">Loading students…</p>}
      {error && <Notice tone="error">Could not load students. Please refresh.</Notice>}
      {data && data.items.length === 0 && (
        <EmptyState title="No students found">
          Students join by registering with your institution join code, or by adding it from their dashboard.
        </EmptyState>
      )}
      {data && data.items.length > 0 && (
        <>
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">Student</th>
                  <th scope="col" className="px-4 py-3 font-medium">Department</th>
                  <th scope="col" className="px-4 py-3 font-medium">Graduation</th>
                  <th scope="col" className="px-4 py-3 font-medium">Primary target role</th>
                  <th scope="col" className="px-4 py-3 font-medium">Profile</th>
                  <th scope="col" className="px-4 py-3 font-medium"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((s) => (
                  <tr key={s.user_id} className="border-t border-slate-100">
                    <td className="px-4 py-3">
                      <p className="font-medium">{s.full_name}</p>
                      <p className="text-slate-500">{s.email}</p>
                    </td>
                    <td className="px-4 py-3">{s.department_name ?? '—'}</td>
                    <td className="px-4 py-3">{s.graduation_year ?? '—'}</td>
                    <td className="px-4 py-3">{s.primary_target_role ?? s.target_roles[0] ?? '—'}</td>
                    <td className="px-4 py-3">{s.profile_completeness}%</td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/students/${s.user_id}`}
                        className="font-semibold text-indigo-600 hover:underline">View profile</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <nav className="flex flex-wrap items-center justify-between gap-3 text-sm" aria-label="Student pages">
            <p className="text-slate-500">
              Showing {data.offset + 1}–{Math.min(data.offset + data.items.length, data.total)} of {data.total} students
            </p>
            <div className="flex gap-2">
              <button className="btn-secondary !py-1.5" disabled={page === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}>Previous</button>
              <span className="self-center text-slate-500">Page {page + 1} of {totalPages}</span>
              <button className="btn-secondary !py-1.5" disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => p + 1)}>Next</button>
            </div>
          </nav>
        </>
      )}
    </div>
  );
}

export function StudentDetailPage() {
  const { userId } = useParams();
  const { data: profile, isLoading, error } = useQuery({
    queryKey: ['student-profile', userId],
    queryFn: () => profileService.byId(userId!),
    enabled: !!userId,
  });
  if (isLoading) return <p className="text-slate-500">Loading student profile…</p>;
  if (error || !profile) {
    return (
      <div className="space-y-4">
        <Notice tone="error">This student profile is not available to your account.</Notice>
        <Link to="/students" className="btn-secondary">Back to students</Link>
      </div>
    );
  }
  const rows: Array<[string, string]> = [
    ['Email', profile.email],
    ['Institution', profile.institution_name ?? '—'],
    ['Department', profile.department_name ?? '—'],
    ['Degree', profile.degree ?? '—'],
    ['Specialisation', profile.specialisation ?? '—'],
    ['Academic year', profile.current_academic_year ? String(profile.current_academic_year) : '—'],
    ['Graduation year', profile.graduation_year ? String(profile.graduation_year) : '—'],
    ['Primary target role', profile.primary_target_role ?? '—'],
    ['Secondary roles', profile.secondary_target_roles.join(', ') || '—'],
    ['Preferred domains', profile.preferred_domains.join(', ') || '—'],
    ['Study availability', profile.weekly_study_hours ? `${profile.weekly_study_hours} hrs/week` : '—'],
    ['Profile completeness', `${profile.profile_completeness}%`],
  ];
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title={profile.full_name}
        subtitle="Self-reported profile information. Verified skill evidence comes from assessments; see Skill Analytics for aggregates."
        action={<Link to="/students" className="btn-secondary">Back to students</Link>} />
      <section className="card">
        <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
          {rows.map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4 border-b border-slate-100 pb-2">
              <dt className="text-slate-500">{label}</dt>
              <dd className="text-right font-medium">{value}</dd>
            </div>
          ))}
        </dl>
        {profile.bio && (
          <div className="mt-5">
            <h2 className="font-semibold">About</h2>
            <p className="mt-1 text-sm text-slate-600">{profile.bio}</p>
          </div>
        )}
        <div className="mt-5 flex flex-wrap gap-3 text-sm">
          {profile.github_url && <a className="font-semibold text-indigo-600 hover:underline" href={profile.github_url} target="_blank" rel="noreferrer">GitHub</a>}
          {profile.linkedin_url && <a className="font-semibold text-indigo-600 hover:underline" href={profile.linkedin_url} target="_blank" rel="noreferrer">LinkedIn</a>}
          {profile.portfolio_url && <a className="font-semibold text-indigo-600 hover:underline" href={profile.portfolio_url} target="_blank" rel="noreferrer">Portfolio</a>}
        </div>
      </section>
    </div>
  );
}

export function InstitutionsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [instForm, setInstForm] = useState({ name: '', code: '', city: '', state: '' });

  const { data: institutions, isLoading } = useQuery({
    queryKey: ['institutions'],
    queryFn: institutionService.list,
  });

  const createInstitution = useMutation({
    mutationFn: () => institutionService.create(instForm),
    onSuccess: (inst) => {
      setNotice({ tone: 'success', text: `Institution created. Student join code: ${inst.join_code}` });
      setInstForm({ name: '', code: '', city: '', state: '' });
      queryClient.invalidateQueries({ queryKey: ['institutions'] });
    },
    onError: (e) => setNotice({ tone: 'error', text: e instanceof Error ? e.message : 'Failed' }),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Institutions & Departments"
        subtitle="Students link to an institution with its private join code. Share that code only with your own students." />
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}

      {user?.role === 'platform_admin' && (
        <form className="card grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => { e.preventDefault(); createInstitution.mutate(); }}>
          <h2 className="font-semibold sm:col-span-2">Create institution</h2>
          <div>
            <label className="label" htmlFor="inst-name">Institution name</label>
            <input id="inst-name" required className="input" value={instForm.name}
              onChange={(e) => setInstForm({ ...instForm, name: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="inst-code">Public code</label>
            <input id="inst-code" required className="input" placeholder="e.g. INST-A" value={instForm.code}
              onChange={(e) => setInstForm({ ...instForm, code: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="inst-city">City</label>
            <input id="inst-city" className="input" value={instForm.city}
              onChange={(e) => setInstForm({ ...instForm, city: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="inst-state">State</label>
            <input id="inst-state" className="input" value={instForm.state}
              onChange={(e) => setInstForm({ ...instForm, state: e.target.value })} />
          </div>
          <button className="btn-primary sm:col-span-2" disabled={createInstitution.isPending}>
            Create institution
          </button>
        </form>
      )}

      {isLoading && <p className="text-slate-500">Loading institutions…</p>}
      {(institutions ?? []).map((inst) => (
        <InstitutionCard key={inst.id} institution={inst}
          canManage={user?.role === 'platform_admin' || user?.role === 'college_admin'}
          isPlatformAdmin={user?.role === 'platform_admin'}
          onNotice={setNotice} />
      ))}
      {institutions && institutions.length === 0 && (
        <EmptyState title="No institutions visible">No institutions are linked to your account yet.</EmptyState>
      )}
    </div>
  );
}

function InstitutionCard({ institution, canManage, isPlatformAdmin, onNotice }: {
  institution: Institution;
  canManage: boolean;
  isPlatformAdmin: boolean;
  onNotice: (notice: { tone: 'success' | 'error'; text: string }) => void;
}) {
  const queryClient = useQueryClient();
  const [deptForm, setDeptForm] = useState({ name: '', code: '' });
  const [editForm, setEditForm] = useState({
    name: institution.name, city: institution.city ?? '', state: institution.state ?? '',
  });
  const [staffForm, setStaffForm] = useState({
    full_name: '', email: '', password: '', role: 'placement_officer',
  });
  const [removeTarget, setRemoveTarget] = useState<{ user_id: string; full_name: string } | null>(null);
  const [assignForm, setAssignForm] = useState({ email: '', role: 'placement_officer', department_id: '' });
  const [editingDept, setEditingDept] = useState<{ id: string; name: string; code: string } | null>(null);

  const { data: departments } = useQuery({
    queryKey: ['departments', institution.id],
    queryFn: () => institutionService.departments(institution.id),
  });
  const { data: staff } = useQuery({
    queryKey: ['staff', institution.id],
    queryFn: () => institutionService.staff(institution.id),
    enabled: canManage,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['institutions'] });
    queryClient.invalidateQueries({ queryKey: ['departments', institution.id] });
    queryClient.invalidateQueries({ queryKey: ['staff', institution.id] });
  };
  const fail = (e: unknown) =>
    onNotice({ tone: 'error', text: e instanceof Error ? e.message : 'Something went wrong' });

  const createDepartment = useMutation({
    mutationFn: () => institutionService.createDepartment(institution.id, deptForm),
    onSuccess: () => { onNotice({ tone: 'success', text: 'Department created.' }); setDeptForm({ name: '', code: '' }); invalidate(); },
    onError: fail,
  });
  const updateInstitution = useMutation({
    mutationFn: () => institutionService.update(institution.id, editForm),
    onSuccess: () => { onNotice({ tone: 'success', text: 'Institution updated.' }); invalidate(); },
    onError: fail,
  });
  const rotateCode = useMutation({
    mutationFn: () => institutionService.rotateJoinCode(institution.id),
    onSuccess: (inst) => { onNotice({ tone: 'success', text: `New student join code: ${inst.join_code}. The old code no longer works.` }); invalidate(); },
    onError: fail,
  });
  const createStaff = useMutation({
    mutationFn: () => institutionService.createStaff(institution.id, staffForm),
    onSuccess: () => {
      onNotice({ tone: 'success', text: 'Staff account created. Share the temporary password securely and ask them to change it.' });
      setStaffForm({ full_name: '', email: '', password: '', role: 'placement_officer' });
      invalidate();
    },
    onError: fail,
  });
  const assignStaff = useMutation({
    mutationFn: () => institutionService.assignStaff(institution.id, {
      email: assignForm.email.trim(),
      role: assignForm.role,
      department_id: assignForm.department_id || undefined,
    }),
    onSuccess: () => {
      onNotice({ tone: 'success', text: 'Existing account assigned as staff. Their previous sessions were signed out; they should sign in again.' });
      setAssignForm({ email: '', role: 'placement_officer', department_id: '' });
      invalidate();
    },
    onError: fail,
  });
  const updateDepartment = useMutation({
    mutationFn: () => institutionService.updateDepartment(
      institution.id, editingDept!.id, { name: editingDept!.name.trim(), code: editingDept!.code.trim() }),
    onSuccess: () => { onNotice({ tone: 'success', text: 'Department updated.' }); setEditingDept(null); invalidate(); },
    onError: fail,
  });
  const removeStaff = useMutation({
    mutationFn: (userId: string) => institutionService.removeStaff(institution.id, userId),
    onSuccess: () => { onNotice({ tone: 'success', text: 'Staff access removed.' }); setRemoveTarget(null); invalidate(); },
    onError: fail,
  });

  return (
    <section className="card space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{institution.name}</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            {[institution.city, institution.state].filter(Boolean).join(', ') || 'Location not set'}
            {' · '}Public code: {institution.code}
          </p>
        </div>
        {institution.join_code && (
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-semibold text-indigo-700">
              Join code: {institution.join_code}
            </span>
            {canManage && (
              <button className="btn-secondary !py-1.5" disabled={rotateCode.isPending}
                onClick={() => rotateCode.mutate()}>Rotate</button>
            )}
          </div>
        )}
      </div>

      <div>
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Departments</h3>
        <div className="mt-2 flex flex-wrap gap-2">
          {(departments ?? []).map((d) => (
            <span key={d.id} className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-sm">
              {d.name} ({d.code})
              {canManage && (
                <button type="button" className="font-semibold text-indigo-600"
                  aria-label={`Edit department ${d.name}`}
                  onClick={() => setEditingDept({ id: d.id, name: d.name, code: d.code })}>
                  Edit
                </button>
              )}
            </span>
          ))}
          {departments && departments.length === 0 && <p className="text-sm text-slate-500">No departments yet.</p>}
        </div>
        {canManage && editingDept && (
          <form className="mt-3 flex flex-wrap items-center gap-3"
            onSubmit={(e) => { e.preventDefault(); updateDepartment.mutate(); }}>
            <label className="sr-only" htmlFor={`edit-dept-name-${institution.id}`}>Edit department name</label>
            <input id={`edit-dept-name-${institution.id}`} required className="input max-w-xs"
              value={editingDept.name}
              onChange={(e) => setEditingDept({ ...editingDept, name: e.target.value })} />
            <label className="sr-only" htmlFor={`edit-dept-code-${institution.id}`}>Edit department code</label>
            <input id={`edit-dept-code-${institution.id}`} required className="input max-w-[140px]"
              value={editingDept.code}
              onChange={(e) => setEditingDept({ ...editingDept, code: e.target.value })} />
            <button className="btn-primary !py-1.5" disabled={updateDepartment.isPending}>Save department</button>
            <button type="button" className="btn-secondary !py-1.5" onClick={() => setEditingDept(null)}>Cancel</button>
          </form>
        )}
        {canManage && (
          <form className="mt-4 flex flex-wrap gap-3"
            onSubmit={(e) => { e.preventDefault(); createDepartment.mutate(); }}>
            <label className="sr-only" htmlFor={`dept-name-${institution.id}`}>Department name</label>
            <input id={`dept-name-${institution.id}`} required className="input max-w-xs"
              placeholder="Department name" value={deptForm.name}
              onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })} />
            <label className="sr-only" htmlFor={`dept-code-${institution.id}`}>Department code</label>
            <input id={`dept-code-${institution.id}`} required className="input max-w-[140px]"
              placeholder="Code" value={deptForm.code}
              onChange={(e) => setDeptForm({ ...deptForm, code: e.target.value })} />
            <button className="btn-secondary" disabled={createDepartment.isPending}>Add department</button>
          </form>
        )}
      </div>

      {canManage && (
        <>
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Staff</h3>
            {(staff ?? []).length === 0
              ? <p className="mt-2 text-sm text-slate-500">No staff accounts yet.</p>
              : (
                <ul className="mt-2 divide-y divide-slate-100">
                  {(staff ?? []).map((member) => (
                    <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
                      <div>
                        <p className="font-medium">{member.full_name}</p>
                        <p className="text-slate-500">
                          {member.email} · {member.role === 'college_admin' ? 'College Administrator' : 'Placement Officer'}
                          {member.department_name ? ` · ${member.department_name}` : ''}
                          {!member.is_active ? ' · Deactivated' : ''}
                        </p>
                      </div>
                      <button className="btn-secondary !py-1.5 !text-red-600"
                        onClick={() => setRemoveTarget(member)}>Remove access</button>
                    </li>
                  ))}
                </ul>
              )}
            <form className="mt-4 grid gap-3 sm:grid-cols-2"
              onSubmit={(e) => { e.preventDefault(); createStaff.mutate(); }}>
              <h4 className="font-medium sm:col-span-2">Add staff member</h4>
              <input required className="input" placeholder="Full name" aria-label="Staff full name"
                value={staffForm.full_name}
                onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })} />
              <input required type="email" className="input" placeholder="Email" aria-label="Staff email"
                value={staffForm.email}
                onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })} />
              <input required type="password" minLength={10} className="input"
                placeholder="Temporary password (10+ chars, letter + number)" aria-label="Temporary password"
                value={staffForm.password}
                onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })} />
              <select className="input" aria-label="Staff role" value={staffForm.role}
                onChange={(e) => setStaffForm({ ...staffForm, role: e.target.value })}>
                <option value="placement_officer">Placement Officer</option>
                {isPlatformAdmin && <option value="college_admin">College Administrator</option>}
              </select>
              <button className="btn-primary sm:col-span-2" disabled={createStaff.isPending}>
                Create staff account
              </button>
            </form>
            <form className="mt-5 grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2"
              onSubmit={(e) => { e.preventDefault(); assignStaff.mutate(); }}>
              <div className="sm:col-span-2">
                <h4 className="font-medium">Assign an existing account as staff</h4>
                <p className="mt-0.5 text-sm text-slate-500">
                  The account must already exist, be active, and not belong to another
                  institution. Assigning changes their role and signs out their sessions.
                  {!isPlatformAdmin && ' Only a platform administrator can assign a college administrator or reassign existing staff.'}
                </p>
              </div>
              <input required type="email" className="input" placeholder="Existing account email"
                aria-label="Existing account email" value={assignForm.email}
                onChange={(e) => setAssignForm({ ...assignForm, email: e.target.value })} />
              <select className="input" aria-label="Assigned staff role" value={assignForm.role}
                onChange={(e) => setAssignForm({ ...assignForm, role: e.target.value })}>
                <option value="placement_officer">Placement Officer</option>
                {isPlatformAdmin && <option value="college_admin">College Administrator</option>}
              </select>
              <select className="input" aria-label="Assigned department" value={assignForm.department_id}
                onChange={(e) => setAssignForm({ ...assignForm, department_id: e.target.value })}>
                <option value="">No department</option>
                {(departments ?? []).map((d) => (
                  <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
                ))}
              </select>
              <button className="btn-secondary" disabled={assignStaff.isPending}>
                Assign existing account
              </button>
            </form>
          </div>

          <form className="grid gap-3 border-t border-slate-100 pt-5 sm:grid-cols-3"
            onSubmit={(e) => { e.preventDefault(); updateInstitution.mutate(); }}>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500 sm:col-span-3">
              Institution details
            </h3>
            <input required className="input" aria-label="Institution name" value={editForm.name}
              onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} />
            <input className="input" aria-label="City" placeholder="City" value={editForm.city}
              onChange={(e) => setEditForm({ ...editForm, city: e.target.value })} />
            <input className="input" aria-label="State" placeholder="State" value={editForm.state}
              onChange={(e) => setEditForm({ ...editForm, state: e.target.value })} />
            <button className="btn-secondary sm:col-span-3" disabled={updateInstitution.isPending}>
              Save institution details
            </button>
          </form>
        </>
      )}

      {removeTarget && (
        <Modal title="Remove staff access?" onClose={() => setRemoveTarget(null)}>
          <p className="text-sm text-slate-600">
            {removeTarget.full_name} will lose access to {institution.name}. If they belong to no
            other institution, their account will be deactivated. Student data is not affected.
          </p>
          <div className="mt-5 flex justify-end gap-3">
            <button className="btn-secondary" onClick={() => setRemoveTarget(null)}>Cancel</button>
            <button className="btn-danger" disabled={removeStaff.isPending}
              onClick={() => removeStaff.mutate(removeTarget.user_id)}>
              Remove access
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}

export function AffiliationsPage() {
  const queryClient = useQueryClient();
  const [collegeId, setCollegeId] = useState('');
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});

  const { data: institutions, isLoading: instLoading } = useQuery({
    queryKey: ['institutions'],
    queryFn: institutionService.list,
  });
  const selectedId = collegeId || institutions?.[0]?.id || '';
  const { data: requests, isLoading, error } = useQuery({
    queryKey: ['affiliation-requests', selectedId],
    queryFn: () => eco.affiliationRequests(selectedId),
    enabled: !!selectedId,
  });
  // Students who explicitly requested verification first, then unverified selections.
  const queue = [...(requests ?? [])].sort((a, b) =>
    (a.affiliation_status === 'pending' ? 0 : 1) - (b.affiliation_status === 'pending' ? 0 : 1));

  const decide = useMutation({
    mutationFn: ({ membershipId, approve }: { membershipId: string; approve: boolean }) =>
      eco.decideAffiliation(selectedId, membershipId, approve, rejectReasons[membershipId]),
    onSuccess: (result) => {
      setNotice({
        tone: 'success',
        text: result.affiliation_status === 'verified'
          ? 'Affiliation verified. The student has been notified.'
          : 'Affiliation not approved. The student was notified with your reason and can request again.',
      });
      queryClient.invalidateQueries({ queryKey: ['affiliation-requests', selectedId] });
    },
    onError: (e) => setNotice({ tone: 'error', text: e instanceof Error ? e.message : 'Decision failed' }),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Affiliation Verification"
        subtitle="Students who selected your college but are not yet verified. Approving marks their college affiliation verified; rejecting requires a reason the student will see." />
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      {instLoading && <p className="text-slate-500">Loading institutions…</p>}
      {institutions && institutions.length === 0 && (
        <EmptyState title="No institutions visible">No institution is linked to your account yet.</EmptyState>
      )}
      {institutions && institutions.length > 1 && (
        <div>
          <label className="label" htmlFor="affiliation-college">Institution</label>
          <select id="affiliation-college" className="input max-w-md" value={selectedId}
            onChange={(e) => setCollegeId(e.target.value)}>
            {institutions.map((inst) => (
              <option key={inst.id} value={inst.id}>{inst.name}</option>
            ))}
          </select>
        </div>
      )}
      {selectedId && isLoading && <p className="text-slate-500">Loading affiliation requests…</p>}
      {selectedId && error && (
        <Notice tone="error">You cannot review affiliations for this institution, or the queue failed to load.</Notice>
      )}
      {selectedId && requests && queue.length === 0 && (
        <EmptyState title="No unverified affiliations">
          Every student who selected this college is verified, or none have selected it yet.
        </EmptyState>
      )}
      {queue.length > 0 && (
        <section className="card">
          <h2 className="font-semibold">Awaiting review ({queue.length})</h2>
          <ul className="mt-2 divide-y divide-slate-100">
            {queue.map((r) => (
              <li key={r.membership_id} className="space-y-2 py-3 text-sm">
                <p>
                  <strong>{r.full_name}</strong>
                  <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">
                    {r.affiliation_status === 'pending' ? 'Verification requested' : 'Selected, unverified'}
                  </span>
                  <span className="block text-slate-500">{r.email}</span>
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" className="btn-primary !py-1.5" disabled={decide.isPending}
                    onClick={() => decide.mutate({ membershipId: r.membership_id, approve: true })}>
                    Approve affiliation
                  </button>
                  <input className="input max-w-sm" placeholder="Rejection reason (required)"
                    aria-label={`Rejection reason for ${r.full_name}`}
                    value={rejectReasons[r.membership_id] ?? ''}
                    onChange={(e) => setRejectReasons({ ...rejectReasons, [r.membership_id]: e.target.value })} />
                  <button type="button" className="btn-secondary !py-1.5"
                    disabled={decide.isPending || !(rejectReasons[r.membership_id] ?? '').trim()}
                    onClick={() => decide.mutate({ membershipId: r.membership_id, approve: false })}>
                    Reject
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
