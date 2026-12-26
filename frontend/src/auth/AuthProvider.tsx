import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { AuthContext } from '@/auth/authContext'
import type { AuthContextValue, AuthNotice, AuthStatus } from '@/auth/authContext'
import {
  createGuestSession,
  fetchCurrentUser,
  loginAccount,
  logoutSession,
  registerAccount,
} from '@/lib/api'
import { clearStoredToken, readStoredToken, storeToken } from '@/lib/authStorage'
import type { AuthCredentials, AuthResponse, AuthUser } from '@/types/auth'

interface AuthSession {
  token: string
  user: AuthUser
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null)
  const [notice, setNotice] = useState<AuthNotice | null>(null)
  const [status, setStatus] = useState<AuthStatus>(() =>
    readStoredToken() ? 'loading' : 'anonymous',
  )

  useEffect(() => {
    const storedToken = readStoredToken()
    if (!storedToken) {
      return
    }

    let cancelled = false
    fetchCurrentUser(storedToken)
      .then((user) => {
        if (cancelled) return
        setSession({ token: storedToken, user })
        setStatus('authenticated')
      })
      .catch(() => {
        if (cancelled) return
        clearStoredToken()
        setSession(null)
        setStatus('anonymous')
      })

    return () => {
      cancelled = true
    }
  }, [])

  const adoptSession = useCallback((response: AuthResponse, nextNotice: AuthNotice): AuthUser => {
    storeToken(response.access_token)
    setSession({ token: response.access_token, user: response.user })
    setNotice(nextNotice)
    setStatus('authenticated')
    return response.user
  }, [])

  const login = useCallback(
    async (credentials: AuthCredentials) =>
      adoptSession(await loginAccount(credentials), 'signed_in'),
    [adoptSession],
  )

  const register = useCallback(
    async (credentials: AuthCredentials) =>
      adoptSession(await registerAccount(credentials), 'registered'),
    [adoptSession],
  )

  const continueAsGuest = useCallback(
    async () => adoptSession(await createGuestSession(), 'guest'),
    [adoptSession],
  )

  const logout = useCallback(async (): Promise<void> => {
    const token = session?.token ?? readStoredToken()
    try {
      if (token) await logoutSession(token)
    } catch {
      // Always clear the local session. If the API was unreachable, the
      // server-side session still expires on its own.
    } finally {
      clearStoredToken()
      setSession(null)
      setNotice(null)
      setStatus('anonymous')
    }
  }, [session?.token])

  const clearNotice = useCallback(() => setNotice(null), [])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user: session?.user ?? null,
      token: session?.token ?? null,
      notice,
      login,
      register,
      continueAsGuest,
      logout,
      clearNotice,
    }),
    [
      status,
      session?.user,
      session?.token,
      notice,
      login,
      register,
      continueAsGuest,
      logout,
      clearNotice,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
