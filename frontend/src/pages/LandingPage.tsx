import {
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
import type { LucideIcon } from 'lucide-react'

import { SystemStatusPanel } from '@/components/health/SystemStatusPanel'

interface ModeCardProps {
  index: string
  phase: string
  icon: LucideIcon
  iconClassName: string
  title: string
  description: string
  bullets: readonly string[]
  footer: string
}

function ModeCard({
  index,
  phase,
  icon: Icon,
  iconClassName,
  title,
  description,
  bullets,
  footer,
}: ModeCardProps) {
  return (
    <article className="flex h-full flex-col rounded-[28px] border border-ink/10 bg-surface p-6 shadow-[0_28px_70px_-48px_rgba(18,37,28,0.45)] sm:p-7">
      <div className="flex items-center justify-between gap-3">
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.22em] text-ink-muted">
          {index}
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/10 bg-paper px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-ink-muted">
          <Clock3 className="h-3 w-3" aria-hidden="true" />
          {phase}
        </span>
      </div>

      <span
        className={`mt-6 flex h-11 w-11 items-center justify-center rounded-2xl ring-1 ${iconClassName}`}
      >
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>

      <h3 className="mt-5 font-serif text-[1.75rem] font-medium leading-tight tracking-[-0.015em] text-ink">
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
    iconClassName: 'bg-[#dff1e7] text-[#0e6a4b] ring-[#1e9b70]/20',
  },
  {
    name: 'Contradicted',
    description: 'A passage from a source asserts something incompatible with the claim.',
    icon: X,
    iconClassName: 'bg-[#f8e5e2] text-[#973831] ring-[#c96860]/20',
  },
  {
    name: 'Unsupported',
    description: 'Sources were readable, but no passage establishes the claim.',
    icon: Minus,
    iconClassName: 'bg-[#fbefd9] text-[#85520d] ring-[#c58f3d]/25',
  },
  {
    name: 'Insufficient evidence',
    description: 'The source could not be read, or the evidence is too ambiguous to decide.',
    icon: CircleHelp,
    iconClassName: 'bg-[#e8e9e3] text-[#4d5a52] ring-[#12251c]/10',
  },
]

const proofPoints = [
  'Claims checked against source text',
  'Original citations preserved',
  'Passage-level evidence',
] as const

export default function LandingPage() {
  return (
    <div className="relative overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-60 [mask-image:linear-gradient(to_bottom,black,transparent_52%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 top-24 h-96 w-96 rounded-full bg-[#b7dcc7]/35 blur-3xl"
      />

      <div className="relative mx-auto max-w-6xl px-5 pb-10 pt-9 sm:px-8 sm:pt-12 lg:px-12 lg:pb-14 lg:pt-14 xl:px-16">
        <section
          aria-labelledby="hero-heading"
          className="grid items-center gap-10 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] xl:gap-12"
        >
          <div>
            <p className="inline-flex items-center gap-2.5 rounded-full border border-brand/15 bg-brand-soft/60 px-3.5 py-1.5 text-[10px] font-bold uppercase tracking-[0.19em] text-brand sm:text-[10.5px]">
              <span className="h-1.5 w-1.5 rounded-full bg-brand" aria-hidden="true" />
              Evidence-first verification · Phase 0 foundation
            </p>

            <h1
              id="hero-heading"
              className="mt-6 max-w-[15ch] text-balance font-serif text-[2.7rem] font-medium leading-[1.02] tracking-[-0.035em] text-ink sm:text-[3.6rem] xl:text-[4.25rem]"
            >
              Answers are easy.{' '}
              <em className="font-normal italic text-brand">Evidence</em> is the hard part.
            </h1>

            <p className="mt-6 max-w-xl text-[15px] leading-7 text-ink-muted sm:text-base">
              VERITRACE isolates each factual claim in an AI answer and checks it against the
              actual text of its sources. Not vibes, not similarity scores — passages you can open
              and read.
            </p>

            <ul className="mt-7 flex flex-wrap gap-x-5 gap-y-2.5">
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
          </div>

          <SystemStatusPanel />
        </section>

        <section
          id="modes"
          aria-labelledby="modes-heading"
          className="mt-16 scroll-mt-24 sm:mt-20"
        >
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <p className="text-[10.5px] font-bold uppercase tracking-[0.22em] text-brand">
                Two ways in
              </p>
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

          <div className="mt-7 grid gap-5 md:grid-cols-2">
            <ModeCard
              index="Mode 01"
              phase="Arrives · Phase 5"
              icon={FileSearch}
              iconClassName="bg-[#dcefe4] text-[#14644b] ring-[#14644b]/10"
              title="Verify an existing answer"
              description="Paste an AI-generated answer and the source URLs it relied on. Each claim is checked against what those pages actually say."
              bullets={[
                'Atomic claim extraction from the answer',
                'Original citation mapping kept for every claim',
                'Supporting and contradicting excerpts, linked to the source',
              ]}
              footer="Interface arrives in Phase 5, after the verification engine lands."
            />
            <ModeCard
              index="Mode 02"
              phase="Arrives · Phase 6"
              icon={Sparkles}
              iconClassName="bg-[#f4ead8] text-[#85520d] ring-[#85520d]/10"
              title="Research a new question"
              description="Start with a question. VERITRACE gathers reliable sources, writes a cited answer, then audits that draft with the same engine."
              bullets={[
                'Web search and readable-content extraction',
                'A separate writer drafts; a separate verifier checks',
                'A research report with a clickable trail of evidence',
              ]}
              footer="Research pipeline arrives in Phase 6, reusing the Phase 4 engine."
            />
          </div>
        </section>

        <section aria-labelledby="verdicts-heading" className="mt-6 sm:mt-8">
          <div className="rounded-[28px] border border-ink/10 bg-surface p-6 shadow-[0_28px_70px_-52px_rgba(18,37,28,0.4)] sm:p-8">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-[0.22em] text-brand">
                  The verdict vocabulary
                </p>
                <h2
                  id="verdicts-heading"
                  className="mt-3 max-w-2xl text-balance font-serif text-[1.75rem] font-medium leading-tight tracking-[-0.02em] text-ink sm:text-[2rem]"
                >
                  Four labels, with one meaningful distinction.
                </h2>
              </div>
              <p className="max-w-sm text-[13px] leading-6 text-ink-muted">
                “No passage supports this” is different from “we could not read the source.”
                VERITRACE keeps those outcomes apart.
              </p>
            </div>

            <ul className="mt-7 grid gap-3.5 sm:grid-cols-2">
              {verdicts.map((verdict) => {
                const Icon = verdict.icon
                return (
                  <li
                    key={verdict.name}
                    className="flex gap-3.5 rounded-2xl border border-ink/10 bg-paper/45 p-4"
                  >
                    <span
                      className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ring-1 ${verdict.iconClassName}`}
                    >
                      <Icon className="h-3.5 w-3.5" strokeWidth={2.75} aria-hidden="true" />
                    </span>
                    <div>
                      <h3 className="text-sm font-bold text-ink">{verdict.name}</h3>
                      <p className="mt-1 text-[13px] leading-5.5 text-ink-muted">
                        {verdict.description}
                      </p>
                    </div>
                  </li>
                )
              })}
            </ul>

            <div className="mt-6 flex items-start gap-3 rounded-2xl border border-brand/10 bg-brand-soft/50 px-4 py-3.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
              <p className="text-[12.5px] leading-5.5 text-ink/80">
                <span className="font-bold text-ink">Credibility is context, not proof.</span> A
                source&apos;s domain and freshness help you judge it, but they never decide whether
                a claim is factually correct.
              </p>
            </div>
          </div>
        </section>

        <footer className="mt-10 flex flex-col gap-2.5 border-t border-ink/10 pt-6 text-[11.5px] leading-5 text-ink-muted sm:flex-row sm:items-center sm:justify-between">
          <p>
            <span className="font-bold tracking-[0.16em] text-ink">VERITRACE</span>
            <span className="mx-2 text-ink/25">/</span>
            Foundation build 0.1.0
          </p>
          <p>Planned stack: React · FastAPI · PostgreSQL · Gemini Flash · Tavily</p>
        </footer>
      </div>
    </div>
  )
}
