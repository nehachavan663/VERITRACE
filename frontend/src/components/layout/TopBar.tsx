import { ArrowUpRight, BookOpenText, Menu } from 'lucide-react'
import { useLocation } from 'react-router-dom'

import { AuthControls } from '@/components/layout/AuthControls'
import { Brand } from '@/components/layout/Brand'
import { StatusPill } from '@/components/layout/StatusPill'
import { API_DOCS_URL } from '@/lib/api'

interface TopBarProps {
  onOpenNav: () => void
  isNavOpen: boolean
}

const pageLabels: Record<string, string> = {
  '/': 'Overview',
  '/login': 'Sign in',
  '/register': 'Create account',
  '/workspace': 'Workspace',
}

export function TopBar({ onOpenNav, isNavOpen }: TopBarProps) {
  const { pathname } = useLocation()
  const pageLabel = pageLabels[pathname] ?? 'Not found'

  return (
    <header className="sticky top-0 z-30 border-b border-ink/10 bg-paper/80 backdrop-blur-xl">
      <div className="flex h-[68px] items-center justify-between gap-2 px-4 sm:gap-3 sm:px-8 lg:px-12 xl:px-16">
        <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
          <button
            type="button"
            onClick={onOpenNav}
            aria-label="Open navigation"
            aria-expanded={isNavOpen}
            aria-controls="mobile-navigation"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-ink/12 bg-surface/80 text-ink transition-all duration-200 hover:border-ink/25 hover:bg-surface active:scale-95 lg:hidden"
          >
            <Menu className="h-4 w-4" aria-hidden="true" />
          </button>

          <div className="lg:hidden">
            <Brand tone="dark" compact markOnly className="sm:hidden" />
            <Brand tone="dark" compact className="hidden sm:flex" />
          </div>

          <p className="hidden items-center gap-2.5 text-[11px] font-bold uppercase tracking-[0.2em] text-ink-muted lg:flex">
            <span className="inline-flex h-5 w-5 items-center justify-center rounded-[6px] border border-ink/10 bg-surface/80">
              <span className="h-1.5 w-1.5 rounded-full bg-brand" aria-hidden="true" />
            </span>
            Workspace
            <span className="text-ink/25" aria-hidden="true">
              /
            </span>
            <span className="text-ink">{pageLabel}</span>
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
          <StatusPill />
          <span className="hidden h-5 w-px bg-ink/10 sm:block" aria-hidden="true" />
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className="group hidden items-center gap-1.5 rounded-full border border-ink/10 bg-surface/70 px-3 py-1.5 text-[11px] font-semibold text-ink-muted transition-all duration-200 hover:border-ink/20 hover:bg-surface hover:text-ink md:inline-flex"
          >
            <BookOpenText className="h-3.5 w-3.5" aria-hidden="true" />
            API docs
            <ArrowUpRight
              className="h-3 w-3 transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </a>
          <span className="hidden h-5 w-px bg-ink/10 sm:block" aria-hidden="true" />
          <AuthControls />
        </div>
      </div>
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-ink/10 to-transparent"
      />
    </header>
  )
}
