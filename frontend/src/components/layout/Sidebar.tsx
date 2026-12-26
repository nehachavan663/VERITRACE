import { ArrowUpRight, FileSearch, History, PanelsTopLeft, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Brand } from '@/components/layout/Brand'
import { API_DOCS_URL } from '@/lib/api'

const upcomingItems = [
  { label: 'Verify an answer', icon: FileSearch, phase: 'Ph 5' },
  { label: 'Research a question', icon: Sparkles, phase: 'Ph 6' },
  { label: 'History & reports', icon: History, phase: 'Next' },
] as const

export function Sidebar() {
  return (
    <aside className="relative hidden overflow-hidden bg-ink-deep px-6 py-7 text-[#f4f1e8] lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:overflow-y-auto">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-24 top-1/3 h-72 w-72 rounded-full bg-[#1f6b52]/25 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-16 top-[-4rem] h-56 w-56 rounded-full bg-[#6fd4ae]/10 blur-3xl"
      />

      <div className="relative">
        <Brand tone="light" />

        <p className="mt-8 max-w-[13.5rem] text-[13px] leading-6 text-white/50">
          A research desk that shows its work — every claim, traced to the passage behind it.
        </p>

        <nav aria-label="Workspace" className="mt-8">
          <p className="px-3 text-[10px] font-bold uppercase tracking-[0.24em] text-white/35">
            Workspace
          </p>
          <ul className="mt-3 space-y-1.5">
            <li>
              <Link
                to="/"
                aria-current="page"
                className="flex items-center gap-3 rounded-xl bg-white/[0.08] px-3 py-2.5 text-[13px] font-semibold text-white ring-1 ring-white/10 transition-colors hover:bg-white/[0.11]"
              >
                <PanelsTopLeft className="h-4 w-4 text-[#9fe0c2]" aria-hidden="true" />
                Overview
                <span className="ml-auto h-1.5 w-1.5 rounded-full bg-[#7ed7b1]" aria-hidden="true" />
              </Link>
            </li>
            {upcomingItems.map((item) => (
              <li key={item.label}>
                <div
                  aria-disabled="true"
                  title={`Planned for ${item.phase === 'Next' ? 'a later phase' : item.phase.replace('Ph', 'Phase')}`}
                  className="flex cursor-not-allowed items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-medium text-white/40"
                >
                  <item.icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                  <span className="ml-auto shrink-0 rounded-full border border-white/10 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-[0.1em] text-white/35">
                    {item.phase}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      <div className="relative mt-auto space-y-4 pt-10">
        <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
          <div className="flex items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-[0.18em]">
            <span className="text-white/55">Foundation</span>
            <span className="text-[#9fe0c2]">Phase 0 / 8</span>
          </div>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/10">
            <div className="h-full w-[12.5%] rounded-full bg-[#7ed7b1]" />
          </div>
          <p className="mt-3 text-[11.5px] leading-5 text-white/45">
            Workspace scaffolding is live. The verification engine lands in Phase 4.
          </p>
        </div>

        <div className="flex items-center justify-between gap-2 px-1 text-[11px] text-white/35">
          <span>v0.1.0 · Foundation</span>
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded font-semibold text-white/50 transition-colors hover:text-white"
          >
            API docs
            <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
          </a>
        </div>
      </div>
    </aside>
  )
}
