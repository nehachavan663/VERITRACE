import { ArrowUpRight, BookOpenText } from 'lucide-react'

import { Brand } from '@/components/layout/Brand'
import { StatusPill } from '@/components/layout/StatusPill'
import { API_DOCS_URL } from '@/lib/api'

export function TopBar() {
  return (
    <header className="sticky top-0 z-30 border-b border-ink/10 bg-paper/85 backdrop-blur-xl">
      <div className="flex h-16 items-center justify-between gap-3 px-5 sm:px-8 lg:px-12 xl:px-16">
        <div className="lg:hidden">
          <Brand tone="dark" compact />
        </div>

        <p className="hidden items-center gap-2.5 text-[11px] font-bold uppercase tracking-[0.2em] text-ink-muted lg:flex">
          Workspace
          <span className="text-ink/25" aria-hidden="true">
            /
          </span>
          <span className="text-ink">Overview</span>
        </p>

        <div className="flex items-center gap-2.5 sm:gap-3">
          <StatusPill />
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-1.5 rounded-full border border-ink/10 bg-surface/70 px-3 py-1.5 text-[11px] font-semibold text-ink-muted transition-colors hover:border-ink/20 hover:text-ink sm:inline-flex"
          >
            <BookOpenText className="h-3.5 w-3.5" aria-hidden="true" />
            API docs
            <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
          </a>
        </div>
      </div>
    </header>
  )
}
