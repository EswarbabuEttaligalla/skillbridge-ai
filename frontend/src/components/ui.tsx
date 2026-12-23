import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';

export function PageHeader({ title, subtitle, action }: {
  title: string; subtitle?: string; action?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-slate-500 sm:text-base">{subtitle}</p>}
      </div>
      {action}
    </header>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card border-dashed text-center">
      <p className="font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function Notice({ children, tone = 'success' }: {
  children: ReactNode; tone?: 'success' | 'error' | 'info';
}) {
  const styles = {
    success: 'bg-teal-50 text-teal-800',
    error: 'bg-red-50 text-red-700',
    info: 'bg-indigo-50 text-indigo-800',
  }[tone];
  return (
    <p role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-xl px-3.5 py-2.5 text-sm ${styles}`}>
      {children}
    </p>
  );
}

/** Password input with an accessible show/hide toggle. */
export function PasswordField({ id, label, autoComplete, registration, error, hint }: {
  id: string;
  label: string;
  autoComplete: string;
  registration: Record<string, unknown>;
  error?: string;
  hint?: string;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <div className="relative">
        <input id={id} type={visible ? 'text' : 'password'} className="input pr-16"
          autoComplete={autoComplete} aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
          {...registration} />
        <button type="button" onClick={() => setVisible((v) => !v)}
          aria-label={visible ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`}
          className="absolute inset-y-0 right-2 my-auto h-8 rounded-lg px-2 text-xs font-semibold text-indigo-600 hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-indigo-600">
          {visible ? 'Hide' : 'Show'}
        </button>
      </div>
      {hint && !error && <p id={`${id}-hint`} className="mt-1 text-xs text-slate-400">{hint}</p>}
      {error && <p id={`${id}-error`} className="mt-1 text-sm text-red-600">{error}</p>}
    </div>
  );
}

/** Accessible modal dialog: labelled, Escape to close, focus moved inside. */
export function Modal({ title, onClose, children }: {
  title: string; onClose: () => void; children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    panelRef.current?.querySelector<HTMLElement>('input, button')?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 p-4 sm:items-center"
      role="presentation" onClick={onClose}>
      <div ref={panelRef} role="dialog" aria-modal="true" aria-label={title}
        className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-lg font-bold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close dialog"
            className="rounded-lg px-2 py-1 text-slate-500 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-indigo-600">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function NotFoundPage({ homeTo = '/', homeLabel = 'Go to your dashboard' }: {
  homeTo?: string; homeLabel?: string;
}) {
  return (
    <div className="mx-auto max-w-md space-y-4 p-10 text-center">
      <p className="text-5xl font-bold text-indigo-600" aria-hidden="true">404</p>
      <h1 className="text-xl font-bold">Page not found</h1>
      <p className="text-sm text-slate-500">
        This page does not exist, or the link you followed is out of date.
        Nothing was changed by opening it.
      </p>
      <Link to={homeTo} className="btn-primary inline-block">{homeLabel}</Link>
    </div>
  );
}
