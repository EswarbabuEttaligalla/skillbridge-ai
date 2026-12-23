import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { accountService } from '../api/services';
import type { Role } from '../types';
import { displayName } from '../utils/displayName';

interface NavItem { to: string; label: string; phase?: string; group?: string }

const STUDENT_NAV: NavItem[] = [
  { to: '/', label: 'Dashboard', group: 'Start here' },
  { to: '/profile', label: 'My Profile', group: 'Start here' },
  { to: '/resume', label: 'Resume Intelligence', group: 'Career journey' },
  { to: '/careers', label: 'Career Explorer', group: 'Career journey' },
  { to: '/assessments', label: 'Assessments', group: 'Career journey' },
  { to: '/skill-gap', label: 'Skill Gap Analysis', group: 'Career journey' },
  { to: '/skills', label: 'My Skills', group: 'Career journey' },
  { to: '/roadmap', label: 'Learning Roadmap', group: 'Career journey' },
  { to: '/interviews', label: 'Interview Practice', group: 'Career journey' },
  { to: '/projects', label: 'Project Recommendations', group: 'Career journey' },
  { to: '/assistant', label: 'AI Career Assistant', group: 'Career journey' },
  { to: '/colleges', label: 'Colleges', group: 'Community' },
  { to: '/discover', label: 'Discover Students', group: 'Community' },
  { to: '/connections', label: 'My Network', group: 'Community' },
  { to: '/communities', label: 'Communities', group: 'Community' },
  { to: '/collab-projects', label: 'Project Collaboration', group: 'Community' },
  { to: '/study-groups', label: 'Study Groups', group: 'Community' },
  { to: '/events', label: 'Events & Opportunities', group: 'Community' },
  { to: '/messages', label: 'Messages', group: 'Community' },
  { to: '/accountability', label: 'Accountability', group: 'Community' },
  { to: '/bookmarks', label: 'Saved Posts', group: 'Community' },
  { to: '/notifications', label: 'Notifications', group: 'Account' },
  { to: '/announcements', label: 'Announcements', group: 'Account' },
  { to: '/settings', label: 'Settings', group: 'Account' },
];

const STAFF_NAV: NavItem[] = [
  { to: '/', label: 'Institution Overview' },
  { to: '/notifications', label: 'Notifications' },
  { to: '/announcements', label: 'Announcements' },
  { to: '/students', label: 'Students' },
  { to: '/affiliations', label: 'Affiliation Verification' },
  { to: '/institutions', label: 'Departments & Staff' },
  { to: '/analytics', label: 'Skill Analytics' },
  { to: '/settings', label: 'Settings' },
];

const ADMIN_NAV: NavItem[] = [
  { to: '/', label: 'Platform Overview' },
  { to: '/admin', label: 'Platform Administration' },
  { to: '/notifications', label: 'Notifications' },
  { to: '/announcements', label: 'Announcements' },
  { to: '/institutions', label: 'Institutions' },
  { to: '/affiliations', label: 'Affiliation Verification' },
  { to: '/students', label: 'Students' },
  { to: '/analytics', label: 'Skill Analytics' },
  { to: '/settings', label: 'Settings' },
];

export const ROLE_LABEL: Record<Role, string> = {
  student: 'Student',
  placement_officer: 'Placement Officer',
  college_admin: 'College Administrator',
  platform_admin: 'Platform Administrator',
};

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <div aria-hidden="true"
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-600 font-bold text-white">
        S
      </div>
      <div className="min-w-0">
        <p className="font-bold leading-tight">SkillBridge AI</p>
        {!compact && (
          <p className="truncate text-xs text-slate-500">Your skills today. Your career tomorrow.</p>
        )}
      </div>
    </div>
  );
}

function NavList({ items, onNavigate }: { items: NavItem[]; onNavigate?: () => void }) {
  return (
    <nav className="space-y-1" aria-label="Primary">
      {items.map((item, idx) => (
        <div key={item.to}>
        {item.group && item.group !== items[idx - 1]?.group && (
          <p className="px-3.5 pb-1 pt-4 text-[11px] font-bold uppercase tracking-wide text-slate-400">{item.group}</p>
        )}
        <NavLink key={item.to} to={item.to} end={item.to === '/'} onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
              isActive ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100'}`}>
          <span>{item.label}</span>
          {item.phase && (
            <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-500">
              {item.phase}
            </span>
          )}
        </NavLink>
        </div>
      ))}
    </nav>
  );
}

function VerifyBanner() {
  const { user } = useAuth();
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle');
  if (!user || user.is_email_verified) return null;
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <p><strong>Verify your email</strong> to secure your account. Check your inbox for the verification link.</p>
      <button type="button" className="btn-secondary !py-1.5" disabled={state === 'sending'}
        onClick={async () => {
          setState('sending');
          try { await accountService.resendVerification(); setState('sent'); }
          catch { setState('error'); }
        }}>
        {state === 'sending' ? 'Sending…' : state === 'sent' ? 'Link sent ✓' : state === 'error' ? 'Try again' : 'Resend link'}
      </button>
    </div>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => { setDrawerOpen(false); setMenuOpen(false); }, [location.pathname]);
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  if (!user) return null;
  const nav = user.role === 'student' ? STUDENT_NAV : user.role === 'platform_admin' ? ADMIN_NAV : STAFF_NAV;
  const initials = displayName(user).split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase();
  const signOut = async () => { await logout(); navigate('/login'); };

  return (
    <div className="mx-auto flex min-h-screen max-w-[1440px]">
      <a href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-xl focus:bg-white focus:px-4 focus:py-2 focus:shadow">
        Skip to main content
      </a>

      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-72 shrink-0 flex-col border-r border-slate-200 bg-white p-5 lg:flex">
        <Logo />
        <div className="mt-8 flex-1 overflow-y-auto">
          <NavList items={nav} />
        </div>
        <div className="border-t border-slate-200 pt-4">
          <p className="truncate text-sm font-semibold">{displayName(user)}</p>
          <p className="truncate text-xs text-slate-500">{ROLE_LABEL[user.role]}</p>
        </div>
      </aside>

      {/* Mobile drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" role="presentation"
            onClick={() => setDrawerOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-white p-5 shadow-xl"
            aria-label="Navigation menu">
            <div className="mb-6 flex items-center justify-between">
              <Logo compact />
              <button type="button" aria-label="Close menu" onClick={() => setDrawerOpen(false)}
                className="rounded-lg px-2 py-1 text-slate-500 hover:bg-slate-100">✕</button>
            </div>
            <div className="flex-1 overflow-y-auto">
              <NavList items={nav} onNavigate={() => setDrawerOpen(false)} />
            </div>
            <p className="border-t border-slate-200 pt-4 text-sm font-semibold">{displayName(user)}</p>
            <p className="text-xs text-slate-500">{ROLE_LABEL[user.role]}</p>
          </aside>
        </div>
      )}

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-40 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button type="button" className="btn-secondary !px-3 lg:hidden"
              aria-label="Open menu" aria-expanded={drawerOpen}
              onClick={() => setDrawerOpen(true)}>
              ☰
            </button>
            <div className="lg:hidden"><Logo compact /></div>
            <p className="hidden text-sm text-slate-500 lg:block">
              {ROLE_LABEL[user.role]} workspace
            </p>
          </div>
          <div className="relative" ref={menuRef}>
            <button type="button" aria-haspopup="menu" aria-expanded={menuOpen}
              onClick={() => setMenuOpen((o) => !o)}
              className="flex items-center gap-2.5 rounded-xl px-2 py-1.5 hover:bg-slate-100">
              <span aria-hidden="true"
                className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-100 text-sm font-bold text-indigo-700">
                {initials}
              </span>
              <span className="hidden text-left sm:block">
                <span className="block max-w-[160px] truncate text-sm font-semibold leading-tight">{displayName(user)}</span>
                <span className="block max-w-[160px] truncate text-xs text-slate-500">{user.email}</span>
              </span>
              <span aria-hidden="true" className="text-slate-400">▾</span>
            </button>
            {menuOpen && (
              <div role="menu"
                className="absolute right-0 mt-2 w-56 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg">
                {user.role === 'student' && (
                  <Link role="menuitem" to="/profile"
                    className="block rounded-xl px-3 py-2 text-sm hover:bg-slate-100">My profile</Link>
                )}
                <Link role="menuitem" to="/settings"
                  className="block rounded-xl px-3 py-2 text-sm hover:bg-slate-100">Settings</Link>
                <button type="button" role="menuitem" onClick={signOut}
                  className="block w-full rounded-xl px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50">
                  Sign out
                </button>
              </div>
            )}
          </div>
        </header>

        <main id="main-content" className="p-4 sm:p-6 lg:p-8">
          <VerifyBanner />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
