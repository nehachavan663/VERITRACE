import { ArrowRight, LoaderCircle, LockKeyhole, Mail, UserRound } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import { postAuthDestination } from '@/auth/redirect'
import { AuthField } from '@/components/auth/AuthField'
import {
  AuthDivider,
  AuthErrorBanner,
  AuthPrimaryButton,
  AuthShell,
} from '@/components/auth/AuthShell'
import { PasswordField } from '@/components/auth/PasswordField'
import { describeAuthError, extractAuthFieldErrors } from '@/lib/authMessages'
import type { AuthFieldErrors } from '@/lib/authMessages'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function redirectedFromProtectedRoute(state: unknown): boolean {
  return typeof state === 'object' && state !== null && 'from' in state
}

export default function LoginPage() {
  const { login, continueAsGuest } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState<AuthFieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isGuestLoading, setIsGuestLoading] = useState(false)

  const isBusy = isSubmitting || isGuestLoading
  const destination = postAuthDestination(location.state)
  const wasRedirected = redirectedFromProtectedRoute(location.state)

  function clearFieldError(field: keyof AuthFieldErrors) {
    setFieldErrors((current) => {
      if (!current[field]) return current
      const next = { ...current }
      delete next[field]
      return next
    })
    setFormError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isBusy) return

    const cleanEmail = email.trim()
    const errors: AuthFieldErrors = {}
    if (!cleanEmail) {
      errors.email = 'Enter your email address.'
    } else if (!EMAIL_PATTERN.test(cleanEmail)) {
      errors.email = 'Enter a valid email address.'
    }
    if (!password) {
      errors.password = 'Enter your password.'
    }

    setFieldErrors(errors)
    setFormError(null)
    if (errors.email || errors.password) return

    setIsSubmitting(true)
    try {
      await login({ email: cleanEmail, password })
      navigate(destination, { replace: true })
    } catch (error) {
      setFieldErrors(extractAuthFieldErrors(error))
      setFormError(describeAuthError(error, 'login'))
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleGuestAccess() {
    if (isBusy) return
    setIsGuestLoading(true)
    setFormError(null)
    try {
      await continueAsGuest()
      navigate(destination, { replace: true })
    } catch (error) {
      setFormError(describeAuthError(error, 'guest'))
    } finally {
      setIsGuestLoading(false)
    }
  }

  return (
    <AuthShell
      step="Access · Sign in"
      eyebrow="Account access"
      title="Welcome back to the trace."
      description="Sign in to open your workspace. Every active session is recorded on the server and can be revoked."
    >
      {wasRedirected && (
        <div
          role="status"
          className="mb-5 flex items-start gap-2.5 rounded-xl border border-brand/15 bg-brand-soft/60 px-3.5 py-3 text-[12px] font-semibold leading-5 text-brand-deep"
        >
          <LockKeyhole className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          Sign in to continue to your workspace.
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <AuthField
          id="login-email"
          label="Email address"
          type="email"
          name="email"
          value={email}
          onChange={(event) => {
            setEmail(event.target.value)
            clearFieldError('email')
          }}
          error={fieldErrors.email}
          placeholder="you@example.com"
          autoComplete="email"
          inputMode="email"
          autoCapitalize="none"
          spellCheck={false}
          autoFocus
          icon={<Mail className="h-4 w-4" />}
        />

        <PasswordField
          id="login-password"
          label="Password"
          name="password"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value)
            clearFieldError('password')
          }}
          error={fieldErrors.password}
          placeholder="Enter your password"
          autoComplete="current-password"
          icon={<LockKeyhole className="h-4 w-4" />}
        />

        <AuthErrorBanner message={formError} />

        <div className="pt-1.5">
          <AuthPrimaryButton loading={isSubmitting} loadingLabel="Signing in…">
            <span className="inline-flex items-center gap-2">
              Sign in securely
              <ArrowRight
                className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </span>
          </AuthPrimaryButton>
        </div>
      </form>

      <AuthDivider>or</AuthDivider>

      <button
        type="button"
        onClick={() => {
          void handleGuestAccess()
        }}
        disabled={isBusy}
        aria-busy={isGuestLoading}
        className="group inline-flex w-full items-center justify-center gap-2 rounded-xl border border-ink/12 bg-surface px-5 py-3.5 text-[13px] font-bold text-ink shadow-[0_12px_28px_-24px_rgba(18,37,28,0.7)] transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-paper/60 active:translate-y-0 disabled:cursor-wait disabled:translate-y-0 disabled:opacity-65"
      >
        {isGuestLoading ? (
          <>
            <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
            Opening guest workspace…
          </>
        ) : (
          <>
            <UserRound className="h-4 w-4 text-brand" aria-hidden="true" />
            Continue as guest
            <ArrowRight
              className="h-3.5 w-3.5 text-ink-muted transition-transform duration-200 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </>
        )}
      </button>
      <p className="mt-2.5 text-center text-[11px] leading-4.5 text-ink-muted/85">
        No email required. Guest sessions last up to 7 days and live in this browser tab.
      </p>

      <p className="mt-7 border-t border-ink/10 pt-5 text-center text-[12.5px] text-ink-muted">
        New to VERITRACE?{' '}
        <Link
          to="/register"
          state={location.state}
          className="font-bold text-brand underline decoration-brand/30 underline-offset-4 transition-colors duration-200 hover:decoration-brand"
        >
          Create an account
        </Link>
      </p>
    </AuthShell>
  )
}
