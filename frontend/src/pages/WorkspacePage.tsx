import { ArrowLeft, CircleCheck, LogOut } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import type { AuthNotice } from '@/auth/authContext'
import { ClaimWorkspace } from '@/components/claims/ClaimWorkspace'
import { HistoryWorkspace } from '@/components/history/HistoryWorkspace'
import { ResearchWorkspace } from '@/components/research/ResearchWorkspace'
import { SourceWorkspace } from '@/components/sources/SourceWorkspace'
import { VerificationWorkspace } from '@/components/verification/VerificationWorkspace'
import type { AuthUser } from '@/types/auth'

const notices: Record<AuthNotice, { title: string; body: string }> = {
  signed_in: { title: 'Signed in.', body: 'Your session is active.' },
  registered: { title: 'Account created.', body: 'Your account is ready and your session is active.' },
  guest: { title: 'Guest workspace ready.', body: 'Anonymous session active. It expires after 7 days.' },
}

function greetingFor(user: AuthUser): string {
  if (user.is_guest) return 'Guest workspace ready.'
  const localPart = (user.email ?? 'researcher').split('@')[0] ?? 'researcher'
  const name = localPart.split(/[._+-]/)[0] || localPart
  return `Welcome back, ${name.charAt(0).toUpperCase()}${name.slice(1)}.`
}

export default function WorkspacePage() {
  const { user, notice, logout, clearNotice } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [isSigningOut, setIsSigningOut] = useState(false)

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(clearNotice, 8000)
    return () => window.clearTimeout(timer)
  }, [notice, clearNotice])

  if (!user) return null

  async function handleSignOut() {
    if (isSigningOut) return
    setIsSigningOut(true)
    navigate('/', { replace: true })
    await logout()
  }

  const activeNotice = notice ? notices[notice] : null
  const isResearch = pathname === '/workspace/research'
  const isHistory = pathname === '/workspace/history'

  return (
    <div className="relative overflow-hidden bg-paper-grain">
      <div className="relative mx-auto max-w-6xl px-5 pb-14 pt-9 sm:px-8 sm:pt-12 lg:px-12">
        {activeNotice && (
          <div role="status" className="mb-7 flex items-start gap-3 rounded-2xl border border-[#1e9b70]/20 bg-[#e4f3eb] px-4 py-3.5 text-[#0d5a41]">
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#1e9b70]/12"><CircleCheck className="h-3.5 w-3.5" aria-hidden="true" /></span>
            <div>
              <p className="text-[12.5px] font-bold">{activeNotice.title}</p>
              <p className="mt-0.5 text-[12px] leading-5 text-[#0d5a41]/75">{activeNotice.body}</p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="eyebrow flex items-center gap-3 text-brand"><span className="h-px w-7 bg-brand/50" aria-hidden="true" />Workspace</p>
            <h1 className="mt-4 font-serif text-[2.4rem] font-medium leading-[1.05] tracking-[-0.03em] text-ink sm:text-[3rem]">{greetingFor(user)}</h1>
            <p className="mt-4 max-w-2xl text-[14.5px] leading-7 text-ink-muted">
              {isResearch ? 'Research a question and verify the cited draft with evidence.' : isHistory ? 'Review and manage your verification and research reports.' : 'Verify citations, inspect evidence, and trace every claim to its source.'}
            </p>
            <p className="mt-3 text-[12px] font-semibold text-ink-muted">
              {user.is_guest ? 'Anonymous workspace identity' : 'Registered VERITRACE account'}
            </p>
            {user.is_guest && <p className="mt-1 text-[12px] text-ink-muted">Guest · expires in 7 days</p>}
          </div>
          <div className="flex items-center gap-3">
            <Link to="/" onClick={clearNotice} className="inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink hover:bg-surface">
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Overview
            </Link>
            <button onClick={() => void handleSignOut()} disabled={isSigningOut} className="inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink hover:bg-surface disabled:opacity-60">
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" /> {isSigningOut ? 'Signing out…' : 'Sign out'}
            </button>
          </div>
        </div>

        <div className="mt-8 space-y-8">
          {isResearch ? <ResearchWorkspace /> : isHistory ? <HistoryWorkspace /> : (
            <>
              <VerificationWorkspace />
              <ClaimWorkspace />
              <SourceWorkspace />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
