import { useEffect } from 'react'

import { SidebarPanel } from '@/components/layout/SidebarPanel'

interface MobileNavProps {
  open: boolean
  onClose: () => void
}

export function MobileNav({ open, onClose }: MobileNavProps) {
  useEffect(() => {
    if (!open) return

    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 lg:hidden">
      <div
        role="presentation"
        onClick={onClose}
        className="backdrop-enter absolute inset-0 bg-ink-deep/60 backdrop-blur-sm"
      />
      <aside
        id="mobile-navigation"
        role="dialog"
        aria-modal="true"
        aria-label="Workspace navigation"
        className="drawer-enter relative flex h-full w-[min(88vw,320px)] flex-col overflow-hidden border-r border-white/10 bg-ink-deep bg-ledger-grid text-[#f4f1e8] shadow-[24px_0_70px_-30px_rgba(4,14,10,0.9)]"
      >
        <SidebarPanel onNavigate={onClose} onClose={onClose} />
      </aside>
    </div>
  )
}
