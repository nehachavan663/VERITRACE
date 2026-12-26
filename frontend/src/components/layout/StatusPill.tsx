import { getSystemState, useSystemHealth } from '@/hooks/useSystemHealth'
import type { SystemState } from '@/types/health'

interface PillStyle {
  label: string
  shortLabel: string
  className: string
  dot: string
  ping: boolean
}

const pillStyles: Record<SystemState, PillStyle> = {
  checking: {
    label: 'Checking system',
    shortLabel: 'Checking',
    className: 'border-ink/10 bg-surface/70 text-ink-muted',
    dot: 'bg-ink-muted/60 animate-pulse',
    ping: false,
  },
  ready: {
    label: 'Systems operational',
    shortLabel: 'Online',
    className: 'border-[#1e9b70]/20 bg-[#e4f3eb] text-[#0d5a41]',
    dot: 'bg-[#1e9b70]',
    ping: true,
  },
  degraded: {
    label: 'Database unavailable',
    shortLabel: 'DB down',
    className: 'border-[#c58f3d]/25 bg-[#fbf1de] text-[#7d4f0e]',
    dot: 'bg-[#c58f3d]',
    ping: false,
  },
  unknown: {
    label: 'Database unknown',
    shortLabel: 'DB unknown',
    className: 'border-[#c58f3d]/25 bg-[#fbf1de] text-[#7d4f0e]',
    dot: 'bg-[#c58f3d]',
    ping: false,
  },
  offline: {
    label: 'API offline',
    shortLabel: 'Offline',
    className: 'border-[#c96860]/25 bg-[#fbe9e7] text-[#8c2d27]',
    dot: 'bg-[#c96860]',
    ping: false,
  },
}

export function StatusPill() {
  const { data, isPending } = useSystemHealth()
  const state = getSystemState(data, isPending)
  const style = pillStyles[state]

  return (
    <span
      role="status"
      className={`inline-flex items-center gap-2 rounded-full border px-2.5 py-1.5 text-[11px] font-semibold whitespace-nowrap transition-colors duration-500 sm:px-3 ${style.className}`}
    >
      <span className="relative flex h-1.5 w-1.5 shrink-0" aria-hidden="true">
        {style.ping && (
          <span className={`signal-ping absolute inline-flex h-full w-full rounded-full ${style.dot}`} />
        )}
        <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${style.dot}`} />
      </span>
      <span className="hidden sm:inline">{style.label}</span>
      <span className="sm:hidden">{style.shortLabel}</span>
    </span>
  )
}
