import { getSystemState, useSystemHealth } from '@/hooks/useSystemHealth'
import type { SystemState } from '@/types/health'

const pillStyles: Record<SystemState, { label: string; className: string; dot: string }> = {
  checking: {
    label: 'Checking system',
    className: 'border-ink/10 bg-surface/70 text-ink-muted',
    dot: 'bg-ink-muted/60 animate-pulse',
  },
  ready: {
    label: 'Systems operational',
    className: 'border-[#1e9b70]/20 bg-[#e4f3eb] text-[#0d5a41]',
    dot: 'bg-[#1e9b70]',
  },
  degraded: {
    label: 'Database unavailable',
    className: 'border-[#c58f3d]/25 bg-[#fbf1de] text-[#7d4f0e]',
    dot: 'bg-[#c58f3d]',
  },
  unknown: {
    label: 'Database unknown',
    className: 'border-[#c58f3d]/25 bg-[#fbf1de] text-[#7d4f0e]',
    dot: 'bg-[#c58f3d]',
  },
  offline: {
    label: 'API offline',
    className: 'border-[#c96860]/25 bg-[#fbe9e7] text-[#8c2d27]',
    dot: 'bg-[#c96860]',
  },
}

export function StatusPill() {
  const { data, isPending } = useSystemHealth()
  const state = getSystemState(data, isPending)
  const style = pillStyles[state]

  return (
    <span
      role="status"
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] font-semibold whitespace-nowrap ${style.className}`}
    >
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${style.dot}`} aria-hidden="true" />
      {style.label}
    </span>
  )
}
