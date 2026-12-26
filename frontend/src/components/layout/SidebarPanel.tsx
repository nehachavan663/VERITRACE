import {
  ArrowUpRight,
  FileSearch,
  History,
  LayoutDashboard,
  PanelsTopLeft,
  Sparkles,
  UserRound,
  X,
} from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import { Brand } from '@/components/layout/Brand'
import { API_DOCS_URL } from '@/lib/api'

const upcomingItems = [
  { label: 'Verify an answer', icon: FileSearch, phase: 'Ph 5' },
  { label: 'Research a question', icon: Sparkles, phase: 'Ph 6' },
  { label: 'History & reports', icon: History, phase: 'Ph 7' },
] as const

interface SidebarPanelProps {
  onNavigate?: () => void
  onClose?: () => void
}

export function SidebarPanel({ onNavigate, onClose }: SidebarPanelProps) {
  const { pathname } = useLocation()
  const { status, user } = useAuth()
  const isOverview = pathname === '/'
  const isWorkspace = pathname === '/workspace'

  return (
    <div className="relative flex h-full w-full flex-col overflow-y-auto px-6 py-7">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-24 top-1/3 h-72 w-72 rounded-full bg-[#1f6b52]/25 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-16 top-[-4rem] h-56 w-56 rounded-full bg-[#6fd4ae]/10 blur-3xl"
      />

      <div className="relative">
        <div className="flex items-center justify-between gap-3">
          <Brand tone="light" />
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation"
              className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-white/[0.05] text-white/65 transition-all duration-200 hover:border-white/20 hover:bg-white/10 hover:text-white active:scale-95"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        <p className="mt-7 max-w-[14.5rem] text-[13px] leading-6 text-white/50">
          A research desk that shows its work. Every claim traced to the passage behind it.
        </p>

        <nav aria-label="Workspace" className="mt-9">
          <p className="px-3 text-[10px] font-bold uppercase tracking-[0.24em] text-white/35">
            Workspace
          </p>
          <ul className="mt-3 space-y-1.5">
            <li>
              <Link
                to="/"
                onClick={onNavigate}
                aria-current={isOverview ? 'page' : undefined}
                className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-semibold transition-all duration-300 ${
                  isOverview
                    ? 'bg-white/[0.085] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.07)] ring-1 ring-white/10'
                    : 'text-white/60 hover:bg-white/[0.05] hover:text-white'
                }`}
              >
                {isOverview && (
                  <span
                    aria-hidden="true"
                    className="absolute -left-px top-1/2 h-5 w-[2px] -translate-y-1/2 rounded-full bg-[#8ad9b9]"
                  />
                )}
                <PanelsTopLeft
                  className={`h-4 w-4 transition-colors duration-300 ${
                    isOverview ? 'text-[#9fe0c2]' : 'text-white/40 group-hover:text-[#9fe0c2]'
                  }`}
                  aria-hidden="true"
                />
                Overview
                {isOverview && (
                  <span className="relative ml-auto flex h-2 w-2" aria-hidden="true">
                    <span className="signal-ping absolute inline-flex h-full w-full rounded-full bg-[#7ed7b1]" />
                    <span className="relative inline-flex h-2 w-2 rounded-full bg-[#7ed7b1]" />
                  </span>
                )}
              </Link>
            </li>
            <li>
              <Link
                to="/workspace"
                onClick={onNavigate}
                aria-current={isWorkspace ? 'page' : undefined}
                className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-semibold transition-all duration-300 ${
                  isWorkspace
                    ? 'bg-white/[0.085] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.07)] ring-1 ring-white/10'
                    : 'text-white/60 hover:bg-white/[0.05] hover:text-white'
                }`}
              >
                {isWorkspace && (
                  <span
                    aria-hidden="true"
                    className="absolute -left-px top-1/2 h-5 w-[2px] -translate-y-1/2 rounded-full bg-[#8ad9b9]"
                  />
                )}
                <LayoutDashboard
                  className={`h-4 w-4 transition-colors duration-300 ${
                    isWorkspace ? 'text-[#9fe0c2]' : 'text-white/40 group-hover:text-[#9fe0c2]'
                  }`}
                  aria-hidden="true"
                />
                {status === 'authenticated' ? 'My workspace' : 'Workspace'}
                {isWorkspace && (
                  <span className="relative ml-auto flex h-2 w-2" aria-hidden="true">
                    <span className="signal-ping absolute inline-flex h-full w-full rounded-full bg-[#7ed7b1]" />
                    <span className="relative inline-flex h-2 w-2 rounded-full bg-[#7ed7b1]" />
                  </span>
                )}
              </Link>
            </li>
            {upcomingItems.map((item) => (
              <li key={item.label}>
                <div
                  aria-disabled="true"
                  title={`Planned for ${item.phase.replace('Ph', 'Phase')}`}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-medium text-white/35"
                >
                  <item.icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                  <span className="ml-auto shrink-0 rounded-full border border-white/10 bg-white/[0.025] px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-[0.1em] text-white/35">
                    {item.phase}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      <div className="relative mt-auto space-y-4 pt-10">
        {status === 'authenticated' && user && (
          <div className="rounded-2xl border border-white/10 bg-white/[0.045] p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
            <div className="flex items-center gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.06] text-[11px] font-extrabold text-white">
                {user.is_guest ? (
                  <UserRound className="h-4 w-4 text-[#9fe0c2]" aria-hidden="true" />
                ) : (
                  (user.email ?? 'V').charAt(0).toUpperCase()
                )}
              </span>
              <div className="min-w-0">
                <p className="truncate text-[12px] font-bold text-white">
                  {user.is_guest ? 'Guest session' : user.email}
                </p>
                <p className="mt-1 flex items-center gap-1.5 text-[9.5px] font-bold uppercase tracking-[0.12em] text-[#9fe0c2]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#7ed7b1]" aria-hidden="true" />
                  {user.is_guest ? 'Guest access' : 'Signed in'}
                </p>
              </div>
            </div>
            <Link
              to="/workspace"
              onClick={onNavigate}
              className="group mt-4 flex items-center justify-between gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-3 py-2 text-[11px] font-bold text-white/70 transition-all duration-200 hover:border-white/20 hover:bg-white/[0.08] hover:text-white"
            >
              Open workspace
              <ArrowUpRight
                className="h-3 w-3 transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </Link>
          </div>
        )}

        <div className="rounded-2xl border border-white/10 bg-white/[0.045] p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
          <div className="flex items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-[0.18em]">
            <span className="text-white/55">Build</span>
            <span className="text-[#9fe0c2]">Phase 3 / 8</span>
          </div>
          <div className="mt-3 flex gap-1" aria-hidden="true">
            {Array.from({ length: 8 }, (_, index) => (
              <span
                key={index}
                className={`h-1.5 flex-1 rounded-full transition-colors duration-500 ${
                  index < 4
                    ? 'bg-gradient-to-r from-[#64c59e] to-[#9fe0c2] shadow-[0_0_10px_rgba(126,215,177,0.35)]'
                    : 'bg-white/10'
                }`}
              />
            ))}
          </div>
          <p className="mt-3 text-[11.5px] leading-5 text-white/45">
            Source ingestion and atomic claim extraction are live: SSRF-safe fetching, passage
            chunks, ordered claims, and preserved citation mapping. The verification engine lands
            in Phase 4.
          </p>
        </div>

        <div className="flex items-center justify-between gap-2 px-1 text-[11px] text-white/35">
          <span>v0.1.0 · Phase 3</span>
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className="group inline-flex items-center gap-1 rounded font-semibold text-white/50 transition-colors duration-200 hover:text-white"
          >
            API docs
            <ArrowUpRight
              className="h-3 w-3 transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </a>
        </div>
      </div>
    </div>
  )
}
