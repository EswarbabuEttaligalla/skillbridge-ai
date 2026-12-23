import { useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useAuth } from '../context/AuthContext';
import { Logo } from '../components/Layout';
import { api } from '../api/client';
import { Notice, PasswordField } from '../components/ui';
import { accountService } from '../api/services';
import { CollegePicker } from './EcosystemPages';
import type { College } from '../api/ecosystem';

export function EvidenceExplainer() {
  return (
    <section aria-label="How SkillBridge AI works" className="card space-y-3 text-sm text-slate-600">
      <h2 className="text-base font-semibold text-slate-900">How SkillBridge AI works</h2>
      <ol className="list-decimal space-y-1 pl-5">
        <li>Complete your profile and upload your resume.</li>
        <li>Choose a target career and take an assessment.</li>
        <li>See your skill gaps, follow a roadmap, and practise interviews.</li>
      </ol>
      <p><strong className="text-slate-800">Verified means assessment-verified.</strong> Skills mentioned
        on your resume or self-reported in your profile are shown as weaker evidence — they are
        never counted as verified proficiency.</p>
      <p>Skill gaps use <strong className="text-slate-800">Gap = max(0, Required − Verified)</strong>,
        so a new account starts at 0% verified coverage until you take an assessment. That is a
        starting point, not a failure.</p>
    </section>
  );
}

function Shell({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-indigo-50 via-white to-teal-50 p-4 sm:p-5">
      <div className="grid w-full max-w-4xl items-start gap-5 lg:grid-cols-[1fr_28rem]">
        <div className="order-2 lg:order-1"><div className="mb-6 hidden lg:block"><Logo /></div><EvidenceExplainer /></div>
        <div className="card order-1 lg:order-2">
          <h1 className="text-2xl font-bold">{title}</h1>
          <p className="mt-1 text-sm text-slate-500">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

const loginSchema = z.object({
  email: z.string().email('Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
});
type LoginForm = z.infer<typeof loginSchema>;

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<LoginForm>({ resolver: zodResolver(loginSchema) });
  if (user) return <Navigate to="/" replace />;

  return (
    <Shell title="Welcome back" subtitle="Sign in to continue building your career readiness.">
      <form className="space-y-4" onSubmit={handleSubmit(async (values) => {
        setError(null);
        try { await login(values.email, values.password); navigate('/'); }
        catch (e) { setError(e instanceof Error ? e.message : 'Sign-in failed'); }
      })}>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" className="input" autoComplete="email" {...register('email')} />
          {errors.email && <p className="mt-1 text-sm text-red-600">{errors.email.message}</p>}
        </div>
        <PasswordField id="password" label="Password" autoComplete="current-password"
          registration={register('password')} error={errors.password?.message} />
        {error && <p role="alert" className="rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700">{error}</p>}
        <button className="btn-primary w-full" disabled={isSubmitting}>
          {isSubmitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
      <p className="mt-5 text-center text-sm text-slate-500">
        New to SkillBridge? <Link className="font-semibold text-indigo-600" to="/register">Create a student account</Link>
        {' · '}<Link className="font-semibold text-indigo-600" to="/forgot-password">Forgot password?</Link>
      </p>
    </Shell>
  );
}

const registerSchema = z.object({
  full_name: z.string().min(2, 'Enter your full name'),
  email: z.string().email('Enter a valid email'),
  password: z.string().min(10, 'Use at least 10 characters')
    .regex(/[A-Za-z]/, 'Include at least one letter')
    .regex(/\d/, 'Include at least one number'),
  confirm_password: z.string(),
  institution_code: z.string().optional(),
}).refine((v) => v.password === v.confirm_password, {
  message: 'Passwords do not match', path: ['confirm_password'],
});
type RegisterForm = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const { user, register: registerAccount } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [college, setCollege] = useState<College | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<RegisterForm>({ resolver: zodResolver(registerSchema) });
  if (user) return <Navigate to="/" replace />;

  return (
    <Shell title="Create your account" subtitle="Students register here. College staff accounts are created by your institution.">
      <form className="space-y-4" onSubmit={handleSubmit(async (values) => {
        setError(null);
        try {
          await registerAccount({
            full_name: values.full_name, email: values.email, password: values.password,
            institution_code: values.institution_code?.trim() || undefined,
            institution_id: college?.id,
          });
          navigate('/profile');
        } catch (e) { setError(e instanceof Error ? e.message : 'Registration failed'); }
      })}>
        <div>
          <label className="label" htmlFor="full_name">Full name</label>
          <input id="full_name" className="input" autoComplete="name" {...register('full_name')} />
          {errors.full_name && <p className="mt-1 text-sm text-red-600">{errors.full_name.message}</p>}
        </div>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" className="input" autoComplete="email" {...register('email')} />
          {errors.email && <p className="mt-1 text-sm text-red-600">{errors.email.message}</p>}
        </div>
        <PasswordField id="password" label="Password" autoComplete="new-password"
          registration={register('password')} error={errors.password?.message}
          hint="At least 10 characters with a letter and a number. Avoid your name or email." />
        <PasswordField id="confirm_password" label="Confirm password" autoComplete="new-password"
          registration={register('confirm_password')} error={errors.confirm_password?.message} />
        <div>
          <label className="label">Your college <span className="font-normal text-slate-400">(optional)</span></label>
          <CollegePicker selected={college} onSelect={setCollege} />
          <p className="mt-1 text-xs text-slate-400">Search and select your college. This links your affiliation as unverified until your college confirms it.</p>
        </div>
        <div>
          <label className="label" htmlFor="institution_code">College join code <span className="font-normal text-slate-400">(optional, verifies instantly)</span></label>
          <input id="institution_code" className="input" placeholder="e.g. SB-1A2B3C4D" {...register('institution_code')} />
        </div>
        {error && <p role="alert" className="rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700">{error}</p>}
        <button className="btn-primary w-full" disabled={isSubmitting}>
          {isSubmitting ? 'Creating account…' : 'Create student account'}
        </button>
      </form>
      <p className="mt-5 text-center text-sm text-slate-500">
        Already registered? <Link className="font-semibold text-indigo-600" to="/login">Sign in</Link>
      </p>
    </Shell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Shell title="Reset your password" subtitle="We will email you a reset link if an account exists for that address.">
      <form className="space-y-4" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true);
        try {
          const body = await api<{ detail: string }>('/auth/forgot-password',
            { method: 'POST', body: JSON.stringify({ email }) }, false);
          setMessage(body.detail);
        } catch { setMessage('Something went wrong. Please try again.'); }
        finally { setBusy(false); }
      }}>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" required className="input" value={email}
            onChange={(e) => setEmail(e.target.value)} />
        </div>
        {message && <p className="rounded-xl bg-teal-50 px-3.5 py-2.5 text-sm text-teal-800">{message}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</button>
      </form>
      <p className="mt-5 text-center text-sm"><Link className="font-semibold text-indigo-600" to="/login">Back to sign in</Link></p>
    </Shell>
  );
}


const resetSchema = z.object({
  new_password: z.string().min(10, 'Use at least 10 characters')
    .regex(/[A-Za-z]/, 'Include at least one letter')
    .regex(/\d/, 'Include at least one number'),
  confirm_password: z.string(),
}).refine((v) => v.new_password === v.confirm_password, {
  message: 'Passwords do not match', path: ['confirm_password'],
});
type ResetForm = z.infer<typeof resetSchema>;

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<ResetForm>({ resolver: zodResolver(resetSchema) });

  if (!token) {
    return (
      <Shell title="Reset your password" subtitle="This reset link is missing its token.">
        <Notice tone="error">Request a fresh reset link and open it from your email.</Notice>
        <p className="mt-5 text-center text-sm">
          <Link className="font-semibold text-indigo-600" to="/forgot-password">Request a new link</Link>
        </p>
      </Shell>
    );
  }
  return (
    <Shell title="Choose a new password" subtitle="Reset links are single-use and expire after two hours.">
      {done ? (
        <div className="space-y-4">
          <Notice>Password updated. Sign in with your new password.</Notice>
          <button className="btn-primary w-full" onClick={() => navigate('/login')}>Go to sign in</button>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={handleSubmit(async (values) => {
          setError(null);
          try { await accountService.resetPassword(token, values.new_password); setDone(true); }
          catch (e) { setError(e instanceof Error ? e.message : 'Could not reset password'); }
        })}>
          <PasswordField id="new_password" label="New password" autoComplete="new-password"
            registration={register('new_password')} error={errors.new_password?.message}
            hint="At least 10 characters with a letter and a number." />
          <PasswordField id="confirm_password" label="Confirm new password" autoComplete="new-password"
            registration={register('confirm_password')} error={errors.confirm_password?.message} />
          {error && <Notice tone="error">{error}</Notice>}
          <button className="btn-primary w-full" disabled={isSubmitting}>
            {isSubmitting ? 'Updating…' : 'Update password'}
          </button>
        </form>
      )}
    </Shell>
  );
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const [state, setState] = useState<'working' | 'done' | 'error'>('working');
  const [message, setMessage] = useState('');
  useEffect(() => {
    if (!token) { setState('error'); setMessage('This verification link is missing its token.'); return; }
    accountService.verifyEmail(token)
      .then(() => setState('done'))
      .catch((e) => { setState('error'); setMessage(e instanceof Error ? e.message : 'Verification failed'); });
  }, [token]);
  return (
    <Shell title="Email verification" subtitle="Confirming your SkillBridge AI account.">
      {state === 'working' && <p className="text-sm text-slate-500">Verifying…</p>}
      {state === 'done' && <Notice>Your email is verified. Welcome to SkillBridge AI.</Notice>}
      {state === 'error' && <Notice tone="error">{message}</Notice>}
      <p className="mt-5 text-center text-sm">
        <Link className="font-semibold text-indigo-600" to="/">Continue to SkillBridge</Link>
      </p>
    </Shell>
  );
}
