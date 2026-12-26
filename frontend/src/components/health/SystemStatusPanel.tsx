import {
  Activity,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'
import type { ReactNode } from 'react'

import { getSystemState, useSystemHealth } from '@/hooks/useSystemHealth'
import { API_BASE_URL } from '@/lib/api'
import type { SystemHealth, SystemState } from '@/types/health'

interface StatusCopy {
  title: string
  description: string
}

function getCopy(state: SystemState): StatusCopy {
  switch (state) {
    case 'checking':
      return {
        title: 'Checking the stack',
        description: 'Contacting the API, then its PostgreSQL readiness endpoint.',
      }
    case 'ready':
      return {
        title: 'All systems operational',
        description:
          'The frontend is talking to FastAPI, and PostgreSQL passed its readiness probe.',
      }
    case 'degraded':
      return {
        title: 'API is online. Database is not ready.',
        description:
          'The backend answered, but PostgreSQL failed its readiness probe. Check DATABASE_URL and that the database is running.',
      }
    case 'unknown':
      return {
        title: 'API is online. Database status is unknown.',
        description:
          'Liveness passed, but the readiness endpoint could not be read. Check the API logs for details.',
      }
    case 'offline':
      return {
        title: 'API unreachable',
        description: `The browser could not reach ${API_BASE_URL}. Start the backend service, then retry this check.`,
      }
  }
}

const iconStyles: Record<SystemState, string> = {
  checking: 'bg-white/[0.07] text-white/70 ring-white/10',
  ready: 'bg-[#7ed7b1]/15 text-[#9fe0c2] ring-[#7ed7b1]/25',
  degraded: 'bg-[#efb45f]/15 text-[#f3c47e] ring-[#efb45f]/25',
  unknown: 'bg-[#efb45f]/15 text-[#f3c47e] ring-[#efb45f]/25',
  offline: 'bg-[#f08b80]/15 text-[#ffb4ac] ring-[#f08b80]/25',
}

const accentLines: Record<SystemState, string> = {
  checking: 'via-white/25',
  ready: 'via-[#7ed7b1]/70',
  degraded: 'via-[#efb45f]/70',
  unknown: 'via-[#efb45f]/70',
  offline: 'via-[#f08b80]/70',
}

function StatusIcon({ state }: { state: SystemState }) {
  const className = 'h-6 w-6'
  switch (state) {
    case 'checking':
      return <LoaderCircle className={`${className} animate-spin`} aria-hidden="true" />
    case 'ready':
      return <CircleCheck className={className} aria-hidden="true" />
    case 'offline':
      return <CircleAlert className={className} aria-hidden="true" />
    case 'degraded':
      return <CircleAlert className={className} aria-hidden="true" />
    case 'unknown':
      return <CircleHelp className={className} aria-hidden="true" />
  }
}

function apiLabel(health: SystemHealth | undefined, isPending: boolean): string {
  if (health?.api === 'online') return 'Online'
  if (isPending) return 'Checking…'
  return 'Unreachable'
}

function databaseLabel(health: SystemHealth | undefined, isPending: boolean): string {
  if (health?.database === 'connected') return 'Connected'
  if (health?.database === 'unavailable') return 'Unavailable'
  if (isPending) return 'Checking…'
  return 'Unknown'
}

type Tone = 'good' | 'warn' | 'bad' | 'neutral'

const toneDots: Record<Tone, string> = {
  good: 'bg-[#7ed7b1]',
  warn: 'bg-[#efb45f]',
  bad: 'bg-[#f08b80]',
  neutral: 'bg-white/35',
}

function StatusValue({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${toneDots[tone]}`} aria-hidden="true" />
      {children}
    </span>
  )
}

function DetailRow({
  label,
  loading = false,
  children,
}: {
  label: string
  loading?: boolean
  children?: ReactNode
}) {
  return (
    <div className="min-w-0">
      <dt className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/35">{label}</dt>
      <dd className="mt-2 truncate text-[13px] font-semibold text-white/85">
        {loading ? (
          <span className="skeleton inline-block h-3.5 w-24 align-middle" aria-hidden="true" />
        ) : (
          children
        )}
      </dd>
    </div>
  )
}

export function SystemStatusPanel() {
  const { data: health, isPending, isFetching, refetch } = useSystemHealth()
  const state = getSystemState(health, isPending)
  const copy = getCopy(state)

  const build =
    health?.version && health.environment
      ? `v${health.version} · ${health.environment}`
      : health?.version
        ? `v${health.version}`
        : '—'

  const apiTone: Tone = health?.api === 'online' ? 'good' : isPending ? 'neutral' : 'bad'
  const databaseTone: Tone =
    health?.database === 'connected'
      ? 'good'
      : health?.database === 'unavailable'
        ? 'warn'
        : 'neutral'

  return (
    <section
      aria-labelledby="system-status-heading"
      aria-busy={isPending}
      className="relative overflow-hidden rounded-[24px] border border-white/10 bg-ink-deep p-6 text-[#f4f1e8] shadow-[0_36px_90px_-44px_rgba(10,24,18,0.85)] sm:p-7"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-[#2f8f6d]/30 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-24 -left-16 h-52 w-52 rounded-full bg-[#6fd4ae]/10 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-ledger-grid opacity-60 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent to-transparent transition-colors duration-700 ${accentLines[state]}`}
      />

      <div className="relative">
        <div className="flex items-center justify-between gap-4">
          <p className="flex items-center gap-2.5 text-[10.5px] font-bold uppercase tracking-[0.22em] text-white/55">
            <Activity className="h-4 w-4 text-[#8ad9b9]" aria-hidden="true" />
            Live connection
          </p>
          <button
            type="button"
            onClick={() => {
              void refetch()
            }}
            disabled={isFetching}
            aria-label="Refresh connection status"
            title="Refresh connection status"
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-white/[0.05] text-white/65 transition-all duration-200 hover:border-white/20 hover:bg-white/10 hover:text-white active:scale-95 disabled:cursor-wait disabled:opacity-60"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 transition-transform duration-500 ${isFetching ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
          </button>
        </div>

        <div className="mt-7 flex items-start gap-4" role="status" aria-live="polite">
          <span
            className={`relative flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ring-1 transition-colors duration-500 ${iconStyles[state]}`}
          >
            {state === 'ready' && (
              <span
                aria-hidden="true"
                className="signal-ping absolute inset-0 rounded-2xl bg-[#7ed7b1]/20"
              />
            )}
            <StatusIcon state={state} />
          </span>
          <div className="min-w-0 pt-0.5">
            <h2
              id="system-status-heading"
              className="text-balance font-serif text-[1.7rem] font-medium leading-[1.12] tracking-[-0.015em] text-white sm:text-[1.9rem]"
            >
              {copy.title}
            </h2>
            <p className="mt-2.5 text-[13px] leading-6 text-white/55">{copy.description}</p>
            {(state === 'offline' || state === 'degraded' || state === 'unknown') && (
              <button
                type="button"
                onClick={() => {
                  void refetch()
                }}
                disabled={isFetching}
                className="group mt-4 inline-flex items-center gap-2 rounded-lg bg-[#f4f1e8] px-3.5 py-2 text-xs font-bold text-ink-deep shadow-[0_10px_24px_-16px_rgba(0,0,0,0.8)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-white active:translate-y-0 disabled:cursor-wait disabled:opacity-60"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 transition-transform duration-500 ${isFetching ? 'animate-spin' : 'group-hover:rotate-90'}`}
                  aria-hidden="true"
                />
                Retry connection
              </button>
            )}
          </div>
        </div>

        <dl className="mt-7 grid grid-cols-2 gap-x-5 gap-y-5 border-t border-white/10 pt-6">
          <DetailRow label="API">
            <StatusValue tone={apiTone}>{apiLabel(health, isPending)}</StatusValue>
          </DetailRow>
          <DetailRow label="PostgreSQL">
            <StatusValue tone={databaseTone}>{databaseLabel(health, isPending)}</StatusValue>
          </DetailRow>
          <DetailRow label="Service" loading={isPending}>
            {health?.service ?? '—'}
          </DetailRow>
          <DetailRow label="Build" loading={isPending}>
            {build}
          </DetailRow>
        </dl>

        <div className="mt-6 flex items-center gap-3 rounded-xl border border-white/10 bg-black/20 px-3.5 py-2.5">
          <span className="shrink-0 text-[9px] font-bold uppercase tracking-[0.18em] text-white/30">
            Endpoint
          </span>
          <span className="h-3.5 w-px shrink-0 bg-white/10" aria-hidden="true" />
          <p className="min-w-0 break-all font-mono text-[10.5px] leading-5 text-white/55">
            {API_BASE_URL}
          </p>
        </div>
        <p className="mt-3 flex items-start gap-2 text-[11px] leading-5 text-white/35">
          <span
            className="mt-2 h-1 w-1 shrink-0 rounded-full bg-[#7ed7b1]/60"
            aria-hidden="true"
          />
          Auto-checks every 30 seconds. Readiness confirms PostgreSQL, not just the web server.
        </p>
      </div>
    </section>
  )
}
