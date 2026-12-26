import { SidebarPanel } from '@/components/layout/SidebarPanel'

export function Sidebar() {
  return (
    <aside className="relative hidden overflow-hidden border-r border-white/[0.06] bg-ink-deep bg-ledger-grid text-[#f4f1e8] lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:overflow-y-auto">
      <SidebarPanel />
    </aside>
  )
}
