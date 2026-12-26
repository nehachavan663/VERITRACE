import { LoaderCircle, LogIn, LogOut, UserPlus, UserRound } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'

export function AuthControls() {
  const { status, user, logout } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [isSigningOut, setIsSigningOut] = useState(false)

  if (status === 'loading') {
    return (
      <span
        aria-hidden="true"
        className="h-9 w-9 animate-pulse rounded-full border border-ink/8 bg-surface/60 sm:w-[5.75rem]"
      />
    )
  }

  if (status === 'anonymous' || !user) {
    const isOnLogin = pathname === '/login'
    const label = isOnLogin ? 'Create account' : 'Sign in'
    const target = isOnLogin ? '/register' : '/login'
    const Icon = isOnLogin ? UserPlus : LogIn
    return (
      <Link
        to={target}
        aria-label={label}
        className="inline-flex h-9 items-center justify-center gap-1.5 rounded-full border border-ink/12 bg-surface/80 px-2.5 text-[11px] font-bold text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-surface active:translate-y-0 sm:px-3.5"
      >
        <Icon className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
        <span className="hidden sm:inline">{label}</span>
      </Link>
    )
  }

  const isGuest = user.is_guest
  const initial = isGuest ? null : (user.email ?? 'V').charAt(0).toUpperCase()

  async function handleSignOut() {
    if (isSigningOut) return
    setIsSigningOut(true)
    navigate('/', { replace: true })
    await logout()
  }

  return (
    <div className="flex items-center gap-1.5 sm:gap-2">
      <Link
        to="/workspace"
        aria-label={
          isGuest ? 'Open workspace for guest session' : `Open workspace for ${user.email}`
        }
        title={isGuest ? 'Guest workspace' : (user.email ?? 'Workspace')}
        className="group inline-flex h-9 items-center gap-2 rounded-full border border-ink/12 bg-surface/80 pl-1 pr-1 text-[11px] font-bold text-ink transition-all duration-200 hover:border-ink/25 hover:bg-surface lg:pr-3"
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-ink text-[10px] font-extrabold text-[#f4f1e8] transition-colors duration-200 group-hover:bg-brand-deep">
          {isGuest ? (
            <UserRound className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            initial
          )}
        </span>
        <span className="hidden max-w-[8.5rem] truncate lg:inline">
          {isGuest ? 'Guest' : user.email}
        </span>
      </Link>

      <button
        type="button"
        onClick={() => {
          void handleSignOut()
        }}
        disabled={isSigningOut}
        aria-label="Sign out of VERITRACE"
        title="Sign out"
        className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-ink/12 bg-surface/80 text-ink-muted transition-all duration-200 hover:border-[#c96860]/30 hover:bg-[#fbe9e7] hover:text-[#8c2d27] active:scale-95 disabled:cursor-wait disabled:opacity-60"
      >
        {isSigningOut ? (
          <LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        ) : (
          <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
        )}
      </button>
    </div>
  )
}
