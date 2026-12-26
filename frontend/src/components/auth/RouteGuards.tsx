import { LoaderCircle } from 'lucide-react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import { postAuthDestination } from '@/auth/redirect'

export function SessionLoadingScreen({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="relative flex min-h-[calc(100vh-68px)] items-center justify-center overflow-hidden bg-paper-grain px-5"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-45 [mask-image:linear-gradient(to_bottom,black,transparent_70%)]"
      />
      <div className="relative flex flex-col items-center gap-4 text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-ink/10 bg-surface text-brand shadow-[0_18px_40px_-26px_rgba(18,37,28,0.6)]">
          <LoaderCircle className="h-5 w-5 animate-spin" aria-hidden="true" />
        </span>
        <p className="text-[12px] font-bold uppercase tracking-[0.2em] text-ink-muted">{label}</p>
      </div>
    </div>
  )
}

export function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <SessionLoadingScreen label="Restoring your session" />
  }
  if (status === 'anonymous') {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}${location.hash}` }}
      />
    )
  }
  return <Outlet />
}

export function PublicOnlyRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <SessionLoadingScreen label="Checking your session" />
  }
  if (status === 'authenticated') {
    return <Navigate to={postAuthDestination(location.state)} replace />
  }
  return <Outlet />
}
