import { createContext, useContext } from 'react'

import type { AuthCredentials, AuthUser } from '@/types/auth'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'
export type AuthNotice = 'signed_in' | 'registered' | 'guest'

export interface AuthContextValue {
  status: AuthStatus
  user: AuthUser | null
  token: string | null
  notice: AuthNotice | null
  login: (credentials: AuthCredentials) => Promise<AuthUser>
  register: (credentials: AuthCredentials) => Promise<AuthUser>
  continueAsGuest: () => Promise<AuthUser>
  logout: () => Promise<void>
  clearNotice: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return context
}
