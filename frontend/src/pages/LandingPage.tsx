import {
  ArrowDown,
  ArrowRight,
  Check,
  CircleHelp,
  Clock3,
  FileSearch,
  LockKeyhole,
  Minus,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import type { CSSProperties } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useAuth } from '@/auth/authContext'
import { SystemStatusPanel } from '@/components/health/SystemStatusPanel'
import { Reveal } from '@/components/motion/Reveal'

function delayStyle(ms: number): CSSProperties {
  return { '--enter-delay': `${ms}ms` } as CSSProperties
}

interface ModeCardProps {
  number: string
  phase: string
  icon: LucideIcon
  iconClassName: string
  accentLineClassName: string
  title: string
  description: string
  bullets: readonly string[]
  footer: string
}

function ModeCard({
  number,
  phase,
  icon: Icon,
  iconClassName,
  accentLineClassName,
  title,
  description,
  bullets,
  footer,
}: ModeCardProps) {
  return (
    <article className="card-lift group relative flex h-full flex-col overflow-hidden rounded-[20px] border border-ink/10 bg-surface p-6 shadow-[0_28px_70px_-48px_rgba(18,37,28,0.45)] hover:border-brand/25 hover:shadow-[0_34px_80px_-44px_rgba(18,37,28,0.5)] sm:p-7">
      <div
        aria-hidden="true"
        className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent to-transparent ${accentLineClassName}`}
      />

      <div className="flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 font-mono text-[10.5px] font-semibold uppercase tracking-[0.22em] text-ink-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-ink/25" aria-hidden="true" />
          Mode {number}
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/10 bg-paper px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-ink-muted">
          <Clock3 className="h-3 w-3" aria-hidden="true" />
          {phase}
        </span>
      </div>

      <div className="mt-6 flex items-end justify-between gap-4">
        <span
          className={`flex h-11 w-11 items-center justify-center rounded-2xl ring-1 transition-transform duration-300 group-hover:scale-105 ${iconClassName}`}
        >
          <Icon className="h-5 w-5" aria-hidden="true" />
        </span>
        <span
          aria-hidden="true"
          className="select-none font-serif text-[3.25rem] font-medium leading-none tracking-[-0.04em] text-ink/[0.07]"
        >
          {number}
        </span>
      </div>

      <h3 className="mt-4 font-serif text-[1.75rem] font-medium leading-tight tracking-[-0.015em] text-ink">
        {title}
      </h3>
      <p className="mt-3 text-sm leading-6 text-ink-muted">{description}</p>

      <ul className="mt-6 space-y-2.5">
        {bullets.map((bullet) => (
          <li key={bullet} className="flex items-start gap-2.5 text-[13px] leading-5 text-ink">
            <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-brand-soft text-brand">
              <Check className="h-2.5 w-2.5" strokeWidth={3} aria-hidden="true" />
            </span>
            {bullet}
          </li>
        ))}
      </ul>

      <div className="mt-auto pt-7">
        <p className="flex items-center gap-2 rounded-xl border border-dashed border-ink/15 bg-paper/70 px-3.5 py-3 text-[11.5px] font-semibold text-ink-muted">
          <LockKeyhole className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {footer}
        </p>
      </div>
    </article>
  )
}

interface Verdict {
  name: string
  description: string
  icon: LucideIcon
  iconClassName: string
}

const verdicts: readonly Verdict[] = [
  {
    name: 'Supported',
    description: 'A passage from a source explicitly backs the claim.',
    icon: Check,
    iconClassName: 'bg-[#7ed7b1]/15 text-[#9fe0c2] ring-[#7ed7b1]/25',
  },
  {
    name: 'Contradicted',
    description: 'A passage from a source asserts something incompatible with the claim.',
    icon: X,
    iconClassName: 'bg-[#f08b80]/15 text-[#ffb4ac] ring-[#f08b80]/25',
  },
  {
    name: 'Unsupported',
    description: 'Sources were readable, but no passage establishes the claim.',
    icon: Minus,
    iconClassName: 'bg-[#efb45f]/15 text-[#f3c47e] ring-[#efb45f]/25',
  },
  {
    name: 'Insufficient evidence',
    description: 'The source could not be read, or the evidence is too ambiguous to decide.',
    icon: CircleHelp,
    iconClassName: 'bg-white/[0.07] text-white/65 ring-white/15',
  },
]

const proofPoints = [
  'Claims checked against source text',
  'Original citations preserved',
  'Passage-level evidence',
] as const

const traceSteps = [
  {
    number: '01',
    title: 'Isolate the claim',
    description: 'One factual assertion at a time, with its original citation kept intact.',
  },
  {
    number: '02',
    title: 'Retrieve source text',
    description: 'Readable pages are parsed into passages, never reduced to headlines.',
  },
  {
    number: '03',
    title: 'Ground the quote',
    description: 'Every supporting excerpt is matched verbatim against the supplied passage.',
  },
  {
    number: '04',
    title: 'Record the verdict',
    description: 'A separate verifier assigns one of four explicit, defensible labels.',
  },
] as const

export default function LandingPage() {
  const { status, user } = useAuth()
  const isAuthenticated = status === 'authenticated' && user !== null
  const workspacePath = isAuthenticated ? '/workspace' : '/login'

  return (
    <div className="relative overflow-hidden bg-paper-grain">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-55 [mask-image:linear-gradient(to_bottom,black,transparent_48%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 top-24 h-96 w-96 rounded-full bg-[#b7dcc7]/30 blur-3xl"
      />

      <div className="relative mx-auto max-w-6xl px-5 pb-10 pt-9 sm:px-8 sm:pt-12 lg:px-12 lg:pb-14 lg:pt-14 xl:px-16">
        <section
          aria-labelledby="hero-heading"
          className="grid items-center gap-10 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] xl:gap-12"
        >
          <div>
            <div className="hero-rise inline-flex items-center gap-3" style={delayStyle(0)}>
              <span className="h-px w-7 bg-brand/50" aria-hidden="true" />
              <p className="eyebrow text-brand">Verification × Traceability</p>
            </div>

            <h1
              id="hero-heading"
              className="hero-rise mt-6 max-w-[13ch] text-balance font-serif text-[2.75rem] font-medium leading-[0.99] tracking-[-0.035em] text-ink sm:text-[3.65rem] xl:text-[4.2rem]"
              style={delayStyle(80)}
            >
              <span className="block">Don&apos;t just trust the answer.</span>{' '}
              <em className="relative mt-1 inline-block font-normal italic text-brand">
                Trace the evidence.
                <svg
                  viewBox="0 0 300 12"
                  preserveAspectRatio="none"
                  className="pointer-events-none absolute inset-x-0 -bottom-2 h-2.5 w-full text-brand/40"
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M2 8.5C75 2.5 205 2.5 298 6.5"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    className="trace-draw"
                  />
                </svg>
              </em>
            </h1>

            <p
              className="hero-rise mt-7 max-w-xl text-[15px] leading-7 text-ink-muted sm:text-base"
              style={delayStyle(160)}
            >
              <span className="font-semibold text-ink">
                Answers are easy. Evidence is the hard part.
              </span>{' '}
              VERITRACE isolates each factual claim in an AI answer and checks it against the
              actual text of its sources — passages you can open and read, not vibes or similarity
              scores.
            </p>

            <ul
              className="hero-rise mt-7 flex flex-wrap gap-x-5 gap-y-2.5"
              style={delayStyle(240)}
            >
              {proofPoints.map((point) => (
                <li
                  key={point}
                  className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/80"
                >
                  <span className="flex h-4 w-4 items-center justify-center rounded-full bg-brand text-white">
                    <Check className="h-2.5 w-2.5" strokeWidth={3} aria-hidden="true" />
                  </span>
                  {point}
                </li>
              ))}
            </ul>

            <div
              className="hero-rise mt-8 flex flex-wrap items-center gap-3"
              style={delayStyle(320)}
            >
              <Link
                to={workspacePath}
                className="group inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2.5 text-[13px] font-bold text-[#f4f1e8] shadow-[0_16px_34px_-22px_rgba(13,31,23,0.9)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep hover:shadow-[0_20px_38px_-20px_rgba(13,31,23,0.8)] active:translate-y-0"
              >
                {isAuthenticated ? 'Open your workspace' : 'Sign in to the workspace'}
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </Link>
              <a
                href="#modes"
                className="group inline-flex items-center gap-2 rounded-lg border border-ink/15 bg-surface/70 px-4 py-2.5 text-[13px] font-bold text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-ink/30 hover:bg-surface active:translate-y-0"
              >
                See how a trace works
                <ArrowDown
                  className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-y-0.5"
                  aria-hidden="true"
                />
              </a>
              <a
                href="#verdicts"
                className="group inline-flex items-center gap-1.5 px-1.5 py-2 text-[12px] font-bold text-ink-muted underline decoration-ink/20 underline-offset-4 transition-colors duration-200 hover:text-ink hover:decoration-ink/50"
              >
                Read the verdict guide
                <ArrowRight
                  className="h-3 w-3 transition-transform duration-200 group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </a>
            </div>
          </div>

          <div className="hero-rise" style={delayStyle(180)}>
            <SystemStatusPanel />
          </div>
        </section>

        <Reveal className="mt-12 sm:mt-14">
          <section
            aria-label="How a trace is built"
            className="overflow-hidden rounded-[20px] border border-ink/10 bg-surface/75 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)] backdrop-blur-sm"
          >
            <div className="flex items-center justify-between gap-4 border-b border-ink/10 px-5 py-3.5 sm:px-6">
              <p className="eyebrow text-ink-muted">How a trace is built</p>
              <p className="hidden font-mono text-[10px] uppercase tracking-[0.16em] text-ink-muted/70 sm:block">
                Claim → Source → Passage → Verdict
              </p>
            </div>
            <ol className="grid divide-y divide-ink/10 sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x">
              {traceSteps.map((step, index) => (
                <li
                  key={step.number}
                  className={`group flex gap-3.5 px-5 py-5 transition-colors duration-300 hover:bg-white/55 sm:px-6 ${
                    index === 1 ? 'sm:border-l sm:border-ink/10 lg:border-l-0' : ''
                  } ${index >= 2 ? 'sm:border-t sm:border-ink/10 lg:border-t-0' : ''}`}
                >
                  <span className="mt-0.5 font-mono text-[10px] font-bold tracking-[0.12em] text-brand">
                    {step.number}
                  </span>
                  <div>
                    <h2 className="text-[13px] font-bold text-ink">{step.title}</h2>
                    <p className="mt-1.5 text-[12px] leading-5 text-ink-muted">
                      {step.description}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </Reveal>

        <section
          id="modes"
          aria-labelledby="modes-heading"
          className="mt-16 scroll-mt-24 sm:mt-20"
        >
          <Reveal>
            <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <p className="eyebrow text-brand">Two ways in</p>
                <h2
                  id="modes-heading"
                  className="mt-3 max-w-xl text-balance font-serif text-3xl font-medium tracking-[-0.025em] text-ink sm:text-[2.5rem]"
                >
                  One standard of proof.
                </h2>
              </div>
              <p className="max-w-sm text-sm leading-6 text-ink-muted lg:pb-1">
                Both modes lead to the same verification engine, so a claim is judged the same way
                whether you brought it or VERITRACE found it.
              </p>
            </div>
          </Reveal>

          <div className="mt-7 grid gap-5 md:grid-cols-2">
            <Reveal className="h-full">
              <ModeCard
                number="01"
                phase="Extraction live · Verification Phase 5"
                icon={FileSearch}
                iconClassName="bg-[#dcefe4] text-[#14644b] ring-[#14644b]/10"
                accentLineClassName="via-[#1e9b70]/45"
                title="Verify an existing answer"
                description="Paste an AI-generated answer and the source URLs it relied on. Each claim is checked against what those pages actually say."
                bullets={[
                  'Atomic claim extraction from the answer (live in the workspace)',
                  'Original citation mapping kept for every claim',
                  'Supporting and contradicting excerpts, linked to the source',
                ]}
                footer="Claim extraction is live in the workspace; verdicts arrive in Phase 5."
              />
            </Reveal>
            <Reveal className="h-full" delay={100}>
              <ModeCard
                number="02"
                phase="Arrives · Phase 6"
                icon={Sparkles}
                iconClassName="bg-[#f4ead8] text-[#85520d] ring-[#85520d]/10"
                accentLineClassName="via-[#c58f3d]/50"
                title="Research a new question"
                description="Start with a question. VERITRACE gathers reliable sources, writes a cited answer, then audits that draft with the same engine."
                bullets={[
                  'Web search and readable-content extraction',
                  'A separate writer drafts; a separate verifier checks',
                  'A research report with a clickable trail of evidence',
                ]}
                footer="Research pipeline arrives in Phase 6, reusing the Phase 4 engine."
              />
            </Reveal>
          </div>
        </section>

        <Reveal className="mt-8" delay={80}>
          <section
            id="verdicts"
            aria-labelledby="verdicts-heading"
            className="relative scroll-mt-24 overflow-hidden rounded-[24px] border border-white/10 bg-ink-deep p-6 text-[#f4f1e8] shadow-[0_36px_90px_-48px_rgba(10,24,18,0.9)] sm:p-8 lg:p-10"
          >
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#2f8f6d]/25 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 bg-ledger-grid opacity-50 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_72%)]"
            />

            <div className="relative">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
                <div>
                  <p className="eyebrow text-[#9fe0c2]">The verdict vocabulary</p>
                  <h2
                    id="verdicts-heading"
                    className="mt-3 max-w-2xl text-balance font-serif text-[1.85rem] font-medium leading-tight tracking-[-0.02em] text-white sm:text-[2.15rem]"
                  >
                    Four labels, with one meaningful distinction.
                  </h2>
                </div>
                <p className="max-w-sm text-[13px] leading-6 text-white/50">
                  “No passage supports this” is different from “we could not read the source.”
                  VERITRACE keeps those outcomes apart.
                </p>
              </div>

              <ul className="mt-8 grid gap-3.5 sm:grid-cols-2">
                {verdicts.map((verdict) => {
                  const Icon = verdict.icon
                  return (
                    <li
                      key={verdict.name}
                      className="card-lift flex gap-4 rounded-2xl border border-white/10 bg-white/[0.045] p-4 hover:border-white/20 hover:bg-white/[0.07] sm:p-5"
                    >
                      <span
                        className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ring-1 ${verdict.iconClassName}`}
                      >
                        <Icon className="h-4 w-4" strokeWidth={2.75} aria-hidden="true" />
                      </span>
                      <div>
                        <h3 className="text-sm font-bold text-white">{verdict.name}</h3>
                        <p className="mt-1.5 text-[13px] leading-5.5 text-white/55">
                          {verdict.description}
                        </p>
                      </div>
                    </li>
                  )
                })}
              </ul>

              <div className="mt-7 flex items-start gap-3 rounded-2xl border border-[#7ed7b1]/15 bg-[#7ed7b1]/[0.06] px-4 py-4">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
                <p className="text-[12.5px] leading-5.5 text-white/65">
                  <span className="font-bold text-white">Credibility is context, not proof.</span>{' '}
                  A source&apos;s domain and freshness help you judge it, but they never decide
                  whether a claim is factually correct.
                </p>
              </div>
            </div>
          </section>
        </Reveal>

        <footer className="mt-12 flex flex-col gap-3 border-t border-ink/10 pt-6 text-[11.5px] leading-5 text-ink-muted sm:flex-row sm:items-center sm:justify-between">
          <p className="flex items-center gap-3">
            <span className="font-bold tracking-[0.16em] text-ink">VERITRACE</span>
            <span className="h-3 w-px bg-ink/15" aria-hidden="true" />
            <span>Phase 3 build 0.1.0</span>
          </p>
          <p>Planned stack: React · FastAPI · PostgreSQL · Gemini Flash · Tavily</p>
        </footer>
      </div>
    </div>
  )
}
