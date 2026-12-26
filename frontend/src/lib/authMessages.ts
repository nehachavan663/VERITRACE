import { ApiRequestError } from '@/lib/api'
import type { ApiErrorDetail } from '@/types/auth'

export type AuthMode = 'login' | 'register' | 'guest'

export interface AuthFieldErrors {
  email?: string
  password?: string
}

function humanizeDetail(detail: ApiErrorDetail): string {
  const field = detail.field.split('.').at(-1)
  const type = detail.type ?? ''

  if (field === 'email') {
    return 'Enter a valid email address.'
  }
  if (field === 'password') {
    if (type.includes('too_long')) return 'Use 128 characters or fewer.'
    if (type.includes('too_short')) return 'Use at least 8 characters.'
    if (detail.message.toLowerCase().includes('blank')) return 'Password cannot be blank.'
  }
  return detail.message
}

export function extractAuthFieldErrors(error: unknown): AuthFieldErrors {
  if (!(error instanceof ApiRequestError)) return {}

  const fieldErrors: AuthFieldErrors = {}
  for (const detail of error.details) {
    const field = detail.field.split('.').at(-1)
    if (field === 'email' && !fieldErrors.email) {
      fieldErrors.email = humanizeDetail(detail)
    }
    if (field === 'password' && !fieldErrors.password) {
      fieldErrors.password = humanizeDetail(detail)
    }
  }
  return fieldErrors
}

export function describeAuthError(error: unknown, mode: AuthMode): string {
  if (!(error instanceof ApiRequestError) || error.code === 'network_error') {
    return 'We could not reach the VERITRACE API. Make sure the backend is running, then try again.'
  }
  if (mode === 'login' && error.status === 401) {
    return 'That email and password do not match. Check both and try again.'
  }
  if (mode === 'register' && error.status === 409) {
    return 'An account with this email already exists. Sign in instead.'
  }
  if (error.status === 422) {
    const fields = extractAuthFieldErrors(error)
    if (Object.keys(fields).length > 0) {
      return 'Check the highlighted fields and try again.'
    }
  }
  if (error.status !== null && error.status >= 500) {
    return 'The authentication service hit an unexpected error. Please try again.'
  }
  if (mode === 'guest') {
    return error.message || 'Guest access is unavailable right now. Please try again.'
  }
  return error.message
}
