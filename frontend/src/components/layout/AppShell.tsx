import { useCallback, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'

import { MobileNav } from '@/components/layout/MobileNav'
import { Sidebar } from '@/components/layout/Sidebar'
import { TopBar } from '@/components/layout/TopBar'

export function AppShell() {
  const [isNavOpen, setIsNavOpen] = useState(false)
  const location = useLocation()
  const openNav = useCallback(() => setIsNavOpen(true), [])
  const closeNav = useCallback(() => setIsNavOpen(false), [])

  return (
    <div className="min-h-screen bg-paper text-ink lg:grid lg:grid-cols-[280px_minmax(0,1fr)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-ink focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>
      <Sidebar />

      <div className="flex min-h-screen min-w-0 flex-col">
        <TopBar onOpenNav={openNav} isNavOpen={isNavOpen} />
        <MobileNav open={isNavOpen} onClose={closeNav} />
        <main id="main-content" className="flex-1">
          <div key={location.pathname} className="page-enter h-full">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
