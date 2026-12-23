import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { accountService } from '../api/services';
import { useAuth } from '../context/AuthContext';
import { Modal, Notice, PageHeader, PasswordField } from '../components/ui';

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');

  const mustChange = Boolean(user?.must_change_password);
  const { data: sessions, isLoading: sessionsLoading } = useQuery({
    queryKey: ['sessions'],
    queryFn: accountService.sessions,
    // Sessions/export/delete endpoints are blocked until the temporary
    // password is changed; don't fire requests that will 403.
    enabled: !mustChange,
  });
  const revokeSession = useMutation({
    mutationFn: accountService.revokeSession,
    onSuccess: () => {
      setNotice({ tone: 'success', text: 'Session revoked.' });
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
    onError: () => setNotice({ tone: 'error', text: 'Could not revoke that session.' }),
  });

  const exportData = async () => {
    try {
      const data = await accountService.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'skillbridge-my-data.json';
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      setNotice({ tone: 'error', text: 'Export failed. Please try again.' });
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <PageHeader title="Settings" subtitle={`${user?.full_name} · ${user?.email}`} />
      {mustChange && (
        <Notice tone="error">
          Your account was created with a temporary password. Change it below
          to unlock the rest of SkillBridge AI.
        </Notice>
      )}
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}

      <section className="card">
        <h2 className="font-semibold">Your data</h2>
        <p className="mt-1 text-sm text-slate-500">
          Download a JSON copy of your account, memberships and profile.
        </p>
        <button className="btn-secondary mt-4" onClick={exportData} disabled={mustChange}>Export my data</button>
      </section>

      <section className="card">
        <h2 className="font-semibold">Active sessions</h2>
        <p className="mt-1 text-sm text-slate-500">
          Each session is a signed-in browser. Revoke any you do not recognise.
        </p>
        {sessionsLoading && <p className="mt-3 text-sm text-slate-500">Loading sessions…</p>}
        {sessions && sessions.length === 0 && (
          <p className="mt-3 text-sm text-slate-500">No active sessions.</p>
        )}
        <ul className="mt-3 divide-y divide-slate-100">
          {(sessions ?? []).map((session) => (
            <li key={session.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
              <div>
                <p className="font-medium">
                  Signed in {new Date(session.created_at).toLocaleString()}
                  {session.is_current && (
                    <span className="ml-2 rounded-full bg-teal-50 px-2 py-0.5 text-xs font-semibold text-teal-700">
                      This browser
                    </span>
                  )}
                </p>
                <p className="text-slate-500">Expires {new Date(session.expires_at).toLocaleDateString()}</p>
              </div>
              <button className="btn-secondary !py-1.5" disabled={revokeSession.isPending}
                onClick={() => revokeSession.mutate(session.id)}>
                Revoke
              </button>
            </li>
          ))}
        </ul>
        {sessions && sessions.length > 1 && (
          <button className="btn-secondary mt-3"
            onClick={async () => {
              await accountService.revokeAllSessions();
              await logout();
              navigate('/login');
            }}>
            Sign out everywhere
          </button>
        )}
      </section>

      <form className="card space-y-4" onSubmit={async (e) => {
        e.preventDefault();
        if (newPassword !== confirmPassword) {
          setNotice({ tone: 'error', text: 'New passwords do not match.' });
          return;
        }
        try {
          await accountService.changePassword(currentPassword, newPassword);
          setNotice({ tone: 'success', text: 'Password updated. Please sign in again.' });
          await logout();
          navigate('/login');
        } catch (err) {
          setNotice({ tone: 'error', text: err instanceof Error ? err.message : 'Could not change password' });
        }
      }}>
        <h2 className="font-semibold">Change password</h2>
        <p className="text-sm text-slate-500">Changing your password signs out all sessions.</p>
        <PasswordField id="current" label="Current password" autoComplete="current-password"
          registration={{ value: currentPassword, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setCurrentPassword(e.target.value), required: true }} />
        <PasswordField id="next" label="New password" autoComplete="new-password"
          hint="At least 10 characters with a letter and a number."
          registration={{ value: newPassword, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setNewPassword(e.target.value), required: true, minLength: 10 }} />
        <PasswordField id="confirm-next" label="Confirm new password" autoComplete="new-password"
          registration={{ value: confirmPassword, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setConfirmPassword(e.target.value), required: true }} />
        <button className="btn-primary">Change password</button>
      </form>

      <section className="card border-red-200">
        <h2 className="font-semibold text-red-700">Delete account</h2>
        <p className="mt-1 text-sm text-slate-500">
          This permanently deletes your account, profile and sessions. It cannot be undone.
        </p>
        <button className="btn-danger mt-4" onClick={() => setDeleteOpen(true)} disabled={mustChange}>
          Delete my account
        </button>
      </section>

      {deleteOpen && (
        <Modal title="Delete your account?" onClose={() => setDeleteOpen(false)}>
          <form className="space-y-4" onSubmit={async (e) => {
            e.preventDefault();
            try {
              await accountService.deleteAccount(deletePassword);
              await logout();
              navigate('/register');
            } catch (err) {
              setNotice({ tone: 'error', text: err instanceof Error ? err.message : 'Could not delete account' });
              setDeleteOpen(false);
            }
          }}>
            <p className="text-sm text-slate-600">
              This permanently deletes your SkillBridge AI account and profile.
              Export your data first if you want a copy.
            </p>
            <PasswordField id="delete-password" label="Confirm with your password"
              autoComplete="current-password"
              registration={{ value: deletePassword, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setDeletePassword(e.target.value), required: true }} />
            <div className="flex justify-end gap-3">
              <button type="button" className="btn-secondary" onClick={() => setDeleteOpen(false)}>
                Cancel
              </button>
              <button className="btn-danger">Delete permanently</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
