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
  PasswordChecks,
} from '@/components/auth/AuthShell'
import { PasswordField } from '@/components/auth/PasswordField'
import { describeAuthError, extractAuthFieldErrors } from '@/lib/authMessages'
import type { AuthFieldErrors } from '@/lib/authMessages'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

interface RegisterFieldErrors extends AuthFieldErrors {
  confirmPassword?: string
}

export default function RegisterPage() {
  const { register, continueAsGuest } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isGuestLoading, setIsGuestLoading] = useState(false)

  const isBusy = isSubmitting || isGuestLoading
  const destination = postAuthDestination(location.state)

  function clearFieldError(field: keyof RegisterFieldErrors) {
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
    const errors: RegisterFieldErrors = {}
    if (!cleanEmail) {
      errors.email = 'Enter your email address.'
    } else if (!EMAIL_PATTERN.test(cleanEmail)) {
      errors.email = 'Enter a valid email address.'
    }
    if (password.length < 8) {
      errors.password = 'Use at least 8 characters.'
    } else if (password.length > 128) {
      errors.password = 'Use 128 characters or fewer.'
    } else if (!password.trim()) {
      errors.password = 'Password cannot be blank.'
    }
    if (!confirmPassword) {
      errors.confirmPassword = 'Confirm your password.'
    } else if (confirmPassword !== password) {
      errors.confirmPassword = 'Passwords do not match.'
    }

    setFieldErrors(errors)
    setFormError(null)
    if (errors.email || errors.password || errors.confirmPassword) return

    setIsSubmitting(true)
    try {
      await register({ email: cleanEmail, password })
      navigate(destination, { replace: true })
    } catch (error) {
      setFieldErrors(extractAuthFieldErrors(error))
      setFormError(describeAuthError(error, 'register'))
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
      step="Access · Registration"
      eyebrow="Create your account"
      title="Start a traceable record."
      description="Save your identity for the verification workspace. One account will carry you through both verification and research modes."
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <AuthField
          id="register-email"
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

        <div>
          <PasswordField
            id="register-password"
            label="Password"
            name="password"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value)
              clearFieldError('password')
              clearFieldError('confirmPassword')
            }}
            error={fieldErrors.password}
            placeholder="Choose a strong password"
            autoComplete="new-password"
            icon={<LockKeyhole className="h-4 w-4" />}
          />
          <PasswordChecks password={password} />
        </div>

        <PasswordField
          id="register-confirm-password"
          label="Confirm password"
          name="confirmPassword"
          value={confirmPassword}
          onChange={(event) => {
            setConfirmPassword(event.target.value)
            clearFieldError('confirmPassword')
          }}
          error={fieldErrors.confirmPassword}
          placeholder="Re-enter your password"
          autoComplete="new-password"
          icon={<LockKeyhole className="h-4 w-4" />}
        />

        <AuthErrorBanner message={formError} />

        <div className="pt-1.5">
          <AuthPrimaryButton loading={isSubmitting} loadingLabel="Creating account…">
            <span className="inline-flex items-center gap-2">
              Create account
              <ArrowRight
                className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </span>
          </AuthPrimaryButton>
          <p className="mt-2.5 text-center text-[11px] leading-4.5 text-ink-muted/85">
            Passwords are hashed with Argon2id before they touch the database.
          </p>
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
            Continue as guest instead
            <ArrowRight
              className="h-3.5 w-3.5 text-ink-muted transition-transform duration-200 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </>
        )}
      </button>
      <p className="mt-2.5 text-center text-[11px] leading-4.5 text-ink-muted/85">
        Just here to explore? A guest session needs no email and lasts up to 7 days.
      </p>

      <p className="mt-7 border-t border-ink/10 pt-5 text-center text-[12.5px] text-ink-muted">
        Already have an account?{' '}
        <Link
          to="/login"
          state={location.state}
          className="font-bold text-brand underline decoration-brand/30 underline-offset-4 transition-colors duration-200 hover:decoration-brand"
        >
          Sign in
        </Link>
      </p>
    </AuthShell>
  )
}
