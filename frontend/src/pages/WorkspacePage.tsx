import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  CircleCheck,
  Fingerprint,
  KeyRound,
  LoaderCircle,
  LogOut,
  UserRound,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { CSSProperties } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import type { AuthNotice } from '@/auth/authContext'
import { ClaimWorkspace } from '@/components/claims/ClaimWorkspace'
import { Reveal } from '@/components/motion/Reveal'
import { SourceWorkspace } from '@/components/sources/SourceWorkspace'
import { VerificationWorkspace } from '@/components/verification/VerificationWorkspace'
import type { AuthUser } from '@/types/auth'

interface Notice {
  title: string
  body: string
}

const notices: Record<AuthNotice, Notice> = {
  signed_in: {
    title: 'Signed in.',
    body: 'Your session is active. Keep this tab open to stay signed in to the workspace.',
  },
  registered: {
    title: 'Account created.',
    body: 'Your VERITRACE account is ready and your first session is already active.',
  },
  guest: {
    title: 'Guest workspace ready.',
    body: 'You are exploring with an anonymous identity. It needs no email and expires after 7 days.',
  },
}

function greetingFor(user: AuthUser): string {
  if (user.is_guest) return 'Guest workspace ready.'
  const localPart = (user.email ?? 'researcher').split('@')[0] ?? 'researcher'
  const name = localPart.split(/[._+-]/)[0] || localPart
  return `Welcome back, ${name.charAt(0).toUpperCase()}${name.slice(1)}.`
}

function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Unknown'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)
}

function avatarLabel(user: AuthUser): string {
  if (user.is_guest) return 'Guest'
  const source = user.email ?? 'VERITRACE'
  return source.charAt(0).toUpperCase()
}

function delayStyle(ms: number): CSSProperties {
  return { '--enter-delay': `${ms}ms` } as CSSProperties
}

const roadmap = [
  {
    phase: '02–03',
    timing: 'Live',
    title: 'Ingestion and claims',
    detail:
      'SSRF-safe source ingestion, readable extraction, and atomic claim extraction with original citation mapping.',
  },
  {
    phase: '04',
    timing: 'Live',
    title: 'Benchmark retrieval',
    detail:
      'Benchmark-compatible /find, /inspect, and /open endpoints over the same safe retrieval stack.',
  },
  {
    phase: '05',
    timing: 'Live',
    title: 'Verification engine',
    detail:
      'Claim-by-claim verdicts with evidence passages, exact-quote checks, and clear explanations.',
  },
  {
    phase: '06+',
    timing: 'Planned',
    title: 'Research mode',
    detail: 'Research a new question, then verify its cited draft through the same engine.',
  },
] as const

const accessNotes = [
  {
    icon: Fingerprint,
    title: 'Ownership by default',
    detail:
      'Protected requests resolve an account from a signed token and a live server-side session record.',
  },
  {
    icon: KeyRound,
    title: 'Revocable sessions',
    detail:
      'Signing out marks the session revoked, so the access token stops working immediately.',
  },
  {
    icon: UserRound,
    title: 'Guest access stays open',
    detail:
      'A guest identity needs no email or password. It expires automatically after 7 days.',
  },
] as const

export default function WorkspacePage() {
  const { user, notice, logout, clearNotice } = useAuth()
  const navigate = useNavigate()
  const [isSigningOut, setIsSigningOut] = useState(false)

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(clearNotice, 8_000)
    return () => window.clearTimeout(timer)
  }, [notice, clearNotice])

  if (!user) return null

  async function handleSignOut() {
    if (isSigningOut) return
    setIsSigningOut(true)
    // Navigate before clearing the session so the protected-route guard cannot
    // race this navigation and redirect the sign-out to the login screen.
    navigate('/', { replace: true })
    await logout()
  }

  const activeNotice = notice ? notices[notice] : null

  return (
    <div className="relative overflow-hidden bg-paper-grain">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-50 [mask-image:linear-gradient(to_bottom,black,transparent_48%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-36 top-16 h-80 w-80 rounded-full bg-[#b7dcc7]/30 blur-3xl"
      />

      <div className="relative mx-auto max-w-5xl px-5 pb-14 pt-9 sm:px-8 sm:pt-12 lg:px-12 xl:px-16">
        {activeNotice && (
          <div
            role="status"
            className="hero-rise mb-7 flex items-start gap-3 rounded-2xl border border-[#1e9b70]/20 bg-[#e4f3eb] px-4 py-3.5 text-[#0d5a41]"
          >
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#1e9b70]/12">
              <CircleCheck className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-[12.5px] font-bold">{activeNotice.title}</p>
              <p className="mt-0.5 text-[12px] leading-5 text-[#0d5a41]/75">
                {activeNotice.body}
              </p>
            </div>
          </div>
        )}

        <section className="grid gap-8 xl:grid-cols-[minmax(0,1.06fr)_minmax(0,0.94fr)] xl:items-start xl:gap-10">
          <div className="hero-rise" style={delayStyle(0)}>
            <p className="eyebrow flex items-center gap-3 text-brand">
              <span className="h-px w-7 bg-brand/50" aria-hidden="true" />
              Workspace · Account ready
            </p>
            <h1 className="mt-5 max-w-[15ch] text-balance font-serif text-[2.5rem] font-medium leading-[1] tracking-[-0.035em] text-ink sm:text-[3.15rem]">
              {greetingFor(user)}
            </h1>
            <p className="mt-5 max-w-lg text-[14.5px] leading-7 text-ink-muted">
              Your identity is set up and your session is active. Ingest cited sources, extract atomic
              claims, then verify whether the cited evidence actually supports each claim — with
              evidence passages, exact-quote checks, and clear verdicts.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link
                to="/"
                onClick={clearNotice}
                className="group inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2.5 text-[13px] font-bold text-[#f4f1e8] shadow-[0_16px_34px_-22px_rgba(13,31,23,0.9)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep active:translate-y-0"
              >
                <ArrowLeft
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:-translate-x-0.5"
                  aria-hidden="true"
                />
                Back to overview
              </Link>
              <a
                href="#verify"
                className="group inline-flex items-center gap-2 rounded-lg border border-brand/20 bg-brand-soft/70 px-4 py-2.5 text-[13px] font-bold text-brand-deep transition-all duration-200 hover:-translate-y-0.5 hover:border-brand/35 hover:bg-brand-soft active:translate-y-0"
              >
                Verify citations
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </a>
              <a
                href="#claims"
                className="group inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-surface active:translate-y-0"
              >
                Extract claims
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </a>
              <a
                href="#sources"
                className="group inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-surface active:translate-y-0"
              >
                Ingest a source
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </a>
              <a
                href="#roadmap"
                className="group inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-surface active:translate-y-0"
              >
                What happens next
                <ArrowDown
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-y-0.5"
                  aria-hidden="true"
                />
              </a>
            </div>

            <div className="mt-8 hidden rounded-2xl border border-ink/10 bg-surface/70 p-5 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)] xl:block">
              <p className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.18em] text-ink-muted">
                <BadgeCheck className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
                One engine, two modes
              </p>
              <p className="mt-2.5 font-serif text-[1.45rem] font-medium leading-[1.15] tracking-[-0.015em] text-ink">
                Verify an existing answer or research a new question. The claim-to-evidence check
                is the same either way.
              </p>
              <p className="mt-2.5 text-[12.5px] leading-5.5 text-ink-muted">
                Claims stay tied to their original citations, and every verdict must point to an
                exact, readable passage — or say plainly that no passage exists.
              </p>
            </div>
          </div>

          <div className="hero-rise" style={delayStyle(120)}>
            <section
              aria-labelledby="account-heading"
              className="relative overflow-hidden rounded-[24px] border border-white/10 bg-ink-deep p-6 text-[#f4f1e8] shadow-[0_36px_90px_-46px_rgba(10,24,18,0.88)] sm:p-7"
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -right-20 -top-24 h-60 w-60 rounded-full bg-[#2f8f6d]/30 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 bg-ledger-grid opacity-60 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_72%)]"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#7ed7b1]/70 to-transparent"
              />

              <div className="relative">
                <div className="flex items-center justify-between gap-4">
                  <p className="flex items-center gap-2.5 text-[10.5px] font-bold uppercase tracking-[0.22em] text-white/55">
                    <span
                      className="relative flex h-2 w-2"
                      aria-hidden="true"
                    >
                      <span className="signal-ping absolute inline-flex h-full w-full rounded-full bg-[#7ed7b1]" />
                      <span className="relative inline-flex h-2 w-2 rounded-full bg-[#7ed7b1]" />
                    </span>
                    Account
                  </p>
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[#7ed7b1]/20 bg-[#7ed7b1]/10 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-[#9fe0c2]">
                    Active
                  </span>
                </div>

                <h2 id="account-heading" className="sr-only">
                  Your VERITRACE account
                </h2>

                <div className="mt-6 flex items-center gap-4">
                  <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/12 bg-white/[0.06] font-serif text-[1.5rem] font-medium text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]">
                    {user.is_guest ? (
                      <UserRound className="h-6 w-6 text-[#9fe0c2]" aria-hidden="true" />
                    ) : (
                      avatarLabel(user)
                    )}
                  </span>
                  <div className="min-w-0">
                    <p className="break-words font-serif text-[1.45rem] font-medium leading-tight tracking-[-0.015em] text-white">
                      {user.is_guest ? 'Guest session' : user.email}
                    </p>
                    <p className="mt-1.5 text-[12px] text-white/45">
                      {user.is_guest
                        ? 'Anonymous workspace identity'
                        : 'Registered VERITRACE account'}
                    </p>
                  </div>
                </div>

                <dl className="mt-7 grid grid-cols-2 gap-x-5 gap-y-5 border-t border-white/10 pt-6">
                  <div className="min-w-0">
                    <dt className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/35">
                      Account ID
                    </dt>
                    <dd
                      className="mt-2 font-mono text-[12px] font-semibold uppercase tracking-[0.08em] text-white/85"
                      title={user.id}
                    >
                      {user.id.slice(0, 8)}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/35">
                      Member since
                    </dt>
                    <dd className="mt-2 text-[13px] font-semibold text-white/85">
                      {formatDate(user.created_at)}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/35">
                      Session
                    </dt>
                    <dd className="mt-2 inline-flex items-center gap-2 text-[13px] font-semibold text-white/85">
                      <span
                        className="h-1.5 w-1.5 rounded-full bg-[#7ed7b1]"
                        aria-hidden="true"
                      />
                      Active in this tab
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/35">
                      Access
                    </dt>
                    <dd className="mt-2 text-[13px] font-semibold text-white/85">
                      {user.is_guest ? 'Guest · expires in 7 days' : 'Email + password'}
                    </dd>
                  </div>
                </dl>

                {user.is_guest && (
                  <p className="mt-6 rounded-xl border border-[#7ed7b1]/15 bg-[#7ed7b1]/[0.06] px-3.5 py-3 text-[11.5px] leading-5 text-white/60">
                    Guest sessions are tied to this browser tab. Sign out and create an account
                    whenever you want a permanent identity.
                  </p>
                )}

                <button
                  type="button"
                  onClick={() => {
                    void handleSignOut()
                  }}
                  disabled={isSigningOut}
                  aria-busy={isSigningOut}
                  className="group mt-6 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-white/12 bg-white/[0.05] px-4 py-3 text-[12.5px] font-bold text-white/80 transition-all duration-200 hover:border-white/25 hover:bg-white/[0.09] hover:text-white active:scale-[0.99] disabled:cursor-wait disabled:opacity-60"
                >
                  {isSigningOut ? (
                    <>
                      <LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      Signing out…
                    </>
                  ) : (
                    <>
                      <LogOut
                        className="h-3.5 w-3.5 transition-transform duration-200 group-hover:-translate-x-0.5"
                        aria-hidden="true"
                      />
                      Sign out
                      <ArrowRight
                        className="h-3.5 w-3.5 text-white/35 transition-transform duration-200 group-hover:translate-x-0.5"
                        aria-hidden="true"
                      />
                    </>
                  )}
                </button>
              </div>
            </section>
          </div>
        </section>

        <VerificationWorkspace />

        <ClaimWorkspace />

        <SourceWorkspace />

        <Reveal className="mt-10" delay={60}>
          <section
            id="roadmap"
            aria-labelledby="roadmap-heading"
            className="scroll-mt-24 overflow-hidden rounded-[22px] border border-ink/10 bg-surface/75 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)]"
          >
            <div className="border-b border-ink/10 px-5 py-5 sm:px-6 sm:py-6">
              <p className="eyebrow text-brand">What happens next</p>
              <h2
                id="roadmap-heading"
                className="mt-2.5 max-w-2xl text-balance font-serif text-[1.65rem] font-medium leading-tight tracking-[-0.02em] text-ink sm:text-[1.9rem]"
              >
                The shared verification engine is the destination.
              </h2>
              <p className="mt-2.5 max-w-2xl text-[13px] leading-6 text-ink-muted">
                Phase 1 built accounts and sessions. Phase 2 added SSRF-safe source ingestion and
                passage chunks. Phase 3 extracts atomic claims with deterministic citation mapping.
                Phase 4 added benchmark-compatible retrieval, and Phase 5 now verifies whether cited
                sources actually support each claim.
              </p>
            </div>

            <ol className="grid gap-px bg-ink/10 sm:grid-cols-2 xl:grid-cols-4">
              {roadmap.map((item) => (
                <li key={item.phase} className="group bg-surface/95 p-5">
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-brand">
                      Phase {item.phase}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase tracking-[0.12em] ${
                        item.timing === 'Live'
                          ? 'border-brand/20 bg-brand-soft text-brand'
                          : 'border-ink/10 bg-paper text-ink-muted/70'
                      }`}
                    >
                      {item.timing}
                    </span>
                  </div>
                  <h3 className="mt-4 text-[13.5px] font-bold text-ink">{item.title}</h3>
                  <p className="mt-1.5 text-[12px] leading-5 text-ink-muted">{item.detail}</p>
                </li>
              ))}
            </ol>
          </section>
        </Reveal>

        <Reveal className="mt-6" delay={120}>
          <ul className="grid gap-4 md:grid-cols-3">
            {accessNotes.map((note) => {
              const Icon = note.icon
              return (
                <li
                  key={note.title}
                  className="rounded-2xl border border-ink/10 bg-surface/65 p-5 shadow-[0_20px_50px_-46px_rgba(18,37,28,0.45)]"
                >
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand ring-1 ring-brand/10">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <h3 className="mt-4 text-[13px] font-bold text-ink">{note.title}</h3>
                  <p className="mt-1.5 text-[12px] leading-5.5 text-ink-muted">{note.detail}</p>
                </li>
              )
            })}
          </ul>
        </Reveal>
      </div>
    </div>
  )
}
