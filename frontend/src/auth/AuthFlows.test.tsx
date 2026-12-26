import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import {
  ApiRequestError,
  createGuestSession,
  fetchCurrentUser,
  fetchLiveness,
  fetchReadiness,
  fetchSource,
  listSources,
  loginAccount,
  logoutSession,
  registerAccount,
  submitSource,
} from '@/lib/api'
import type { AuthResponse, AuthUser } from '@/types/auth'

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return {
    ...actual,
    fetchLiveness: vi.fn(),
    fetchReadiness: vi.fn(),
    registerAccount: vi.fn(),
    loginAccount: vi.fn(),
    createGuestSession: vi.fn(),
    fetchCurrentUser: vi.fn(),
    logoutSession: vi.fn(),
    listSources: vi.fn(),
    submitSource: vi.fn(),
    fetchSource: vi.fn(),
  }
})

const mockedLiveness = vi.mocked(fetchLiveness)
const mockedReadiness = vi.mocked(fetchReadiness)
const mockedRegister = vi.mocked(registerAccount)
const mockedLogin = vi.mocked(loginAccount)
const mockedGuest = vi.mocked(createGuestSession)
const mockedCurrentUser = vi.mocked(fetchCurrentUser)
const mockedLogout = vi.mocked(logoutSession)
const mockedListSources = vi.mocked(listSources)
const mockedSubmitSource = vi.mocked(submitSource)
const mockedFetchSource = vi.mocked(fetchSource)

const TOKEN_KEY = 'veritrace.auth.token'

const alice: AuthUser = {
  id: '4f0f5c68-1a44-4b59-9d79-d29f9e4fe4c8',
  email: 'alice@example.com',
  is_guest: false,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
}

const guest: AuthUser = {
  id: '0d2fd9c0-2b23-4d3a-98d9-65a1c4c8a321',
  email: null,
  is_guest: true,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
}

function sessionFor(user: AuthUser, token = 'signed-token'): AuthResponse {
  return {
    access_token: token,
    token_type: 'bearer',
    expires_in: 3600,
    user,
  }
}

function renderApp(initialPath = '/') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('VERITRACE Phase 1 authentication flows', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    mockedLiveness.mockResolvedValue({
      status: 'ok',
      service: 'VERITRACE API',
      version: '0.1.0',
      environment: 'test',
    })
    mockedReadiness.mockResolvedValue({
      status: 'ready',
      service: 'VERITRACE API',
      checks: { database: 'ok' },
    })
    mockedCurrentUser.mockRejectedValue(
      new ApiRequestError('Not authenticated.', { status: 401, code: 'unauthorized' }),
    )
    mockedLogout.mockResolvedValue(undefined)
    mockedListSources.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 })
    mockedSubmitSource.mockReset()
    mockedFetchSource.mockReset()
  })

  afterEach(() => {
    window.sessionStorage.clear()
  })

  it('redirects anonymous visitors away from protected routes and signs them in', async () => {
    const user = userEvent.setup()
    mockedLogin.mockResolvedValue(sessionFor(alice))

    renderApp('/workspace')

    expect(
      await screen.findByRole('heading', { name: /welcome back to the trace/i }),
    ).toBeInTheDocument()
    expect(screen.getByText('Sign in to continue to your workspace.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: /sign in securely/i }))

    expect(await screen.findByText('Signed in.')).toBeInTheDocument()
    expect(mockedLogin).toHaveBeenCalledWith({
      email: 'alice@example.com',
      password: 'correct horse battery',
    })
    expect(screen.getAllByText('alice@example.com').length).toBeGreaterThan(0)
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBe('signed-token')
  })

  it('shows a clear error and keeps the token cleared when login fails', async () => {
    const user = userEvent.setup()
    mockedLogin.mockRejectedValue(
      new ApiRequestError('Invalid email or password.', {
        status: 401,
        code: 'authentication_error',
      }),
    )

    renderApp('/login')

    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: /sign in securely/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'That email and password do not match. Check both and try again.',
    )
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBeNull()
    expect(
      screen.getByRole('heading', { name: /welcome back to the trace/i }),
    ).toBeInTheDocument()
  })

  it('validates empty and malformed fields before contacting the API', async () => {
    const user = userEvent.setup()

    renderApp('/login')

    await user.click(screen.getByRole('button', { name: /sign in securely/i }))
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Email address'), 'not-an-email')
    await user.type(screen.getByLabelText('Password'), 'some-password')
    await user.click(screen.getByRole('button', { name: /sign in securely/i }))

    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument()
    expect(mockedLogin).not.toHaveBeenCalled()
  })

  it('toggles password visibility with an accessible control', async () => {
    const user = userEvent.setup()

    renderApp('/login')

    const passwordInput = screen.getByLabelText('Password')
    expect(passwordInput).toHaveAttribute('type', 'password')

    const toggle = screen.getByRole('button', { name: /show password/i })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')

    await user.click(toggle)
    expect(passwordInput).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: /hide password/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    )

    await user.click(screen.getByRole('button', { name: /hide password/i }))
    expect(passwordInput).toHaveAttribute('type', 'password')
  })

  it('registers a new account and opens the workspace', async () => {
    const user = userEvent.setup()
    mockedRegister.mockResolvedValue(sessionFor(alice, 'new-account-token'))

    renderApp('/register')

    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.type(screen.getByLabelText('Confirm password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(await screen.findByText('Account created.')).toBeInTheDocument()
    expect(mockedRegister).toHaveBeenCalledWith({
      email: 'alice@example.com',
      password: 'correct horse battery',
    })
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBe('new-account-token')
    expect(screen.getByText('Registered VERITRACE account')).toBeInTheDocument()
  })

  it('validates password confirmation and reports duplicate emails', async () => {
    const user = userEvent.setup()
    mockedRegister.mockRejectedValue(
      new ApiRequestError('An account with this email already exists.', {
        status: 409,
        code: 'email_exists',
      }),
    )

    renderApp('/register')

    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.type(screen.getByLabelText('Confirm password'), 'different-password')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(mockedRegister).not.toHaveBeenCalled()

    await user.clear(screen.getByLabelText('Confirm password'))
    await user.type(screen.getByLabelText('Confirm password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'An account with this email already exists. Sign in instead.',
    )
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBeNull()
  })

  it('lets visitors continue as a guest and shows guest account state', async () => {
    const user = userEvent.setup()
    mockedGuest.mockResolvedValue(sessionFor(guest, 'guest-token'))

    renderApp('/login')

    await user.click(screen.getByRole('button', { name: /continue as guest/i }))

    expect(
      await screen.findByText('Anonymous workspace identity'),
    ).toBeInTheDocument()
    expect(mockedGuest).toHaveBeenCalledTimes(1)
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBe('guest-token')
    expect(screen.getByText('Guest · expires in 7 days')).toBeInTheDocument()
  })

  it('restores a stored session and redirects public-only auth pages', async () => {
    window.sessionStorage.setItem(TOKEN_KEY, 'restored-token')
    mockedCurrentUser.mockResolvedValue(alice)

    renderApp('/login')

    expect(
      await screen.findByRole('heading', { name: /welcome back, alice/i }),
    ).toBeInTheDocument()
    expect(mockedCurrentUser).toHaveBeenCalledWith('restored-token')
    expect(screen.getAllByText('alice@example.com').length).toBeGreaterThan(0)
  })

  it('clears an invalid stored token and sends the visitor to sign in', async () => {
    window.sessionStorage.setItem(TOKEN_KEY, 'expired-token')

    renderApp('/workspace')

    expect(
      await screen.findByRole('heading', { name: /welcome back to the trace/i }),
    ).toBeInTheDocument()
    expect(mockedCurrentUser).toHaveBeenCalledWith('expired-token')
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBeNull()
  })

  it('signs out, revokes the server session, and clears the local token', async () => {
    const user = userEvent.setup()
    window.sessionStorage.setItem(TOKEN_KEY, 'active-token')
    mockedCurrentUser.mockResolvedValue(alice)

    renderApp('/workspace')

    expect(
      await screen.findByRole('heading', { name: /welcome back, alice/i }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^sign out$/i }))

    await waitFor(() => {
      expect(window.sessionStorage.getItem(TOKEN_KEY)).toBeNull()
    })
    expect(mockedLogout).toHaveBeenCalledWith('active-token')
    expect(
      await screen.findByRole('heading', {
        name: /don't just trust the answer\. trace the evidence\./i,
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^sign in$/i })).toBeInTheDocument()
  })

  it('adapts landing and header actions to the account state', async () => {
    renderApp('/')
    expect(
      screen.getByRole('link', { name: /sign in to the workspace/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^sign in$/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /open your workspace/i })).not.toBeInTheDocument()
  })

  it('shows workspace and account actions on the landing page when signed in', async () => {
    window.sessionStorage.setItem(TOKEN_KEY, 'active-token')
    mockedCurrentUser.mockResolvedValue(alice)

    renderApp('/')

    expect(
      await screen.findByRole('link', { name: /open your workspace/i }),
    ).toBeInTheDocument()
    expect(screen.getByTitle('alice@example.com')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /sign out of veritrace/i })).toBeInTheDocument()
  })
})
