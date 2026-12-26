import { CircleCheck, LoaderCircle, ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'

const traceBrief = [
  {
    number: '01',
    title: 'Claim',
    detail: 'One factual assertion at a time.',
  },
  {
    number: '02',
    title: 'Citation',
    detail: 'The original source mapping stays intact.',
  },
  {
    number: '03',
    title: 'Passage',
    detail: 'The exact source text decides the verdict.',
  },
] as const

interface AuthShellProps {
  step: string
  eyebrow: string
  title: string
  description: string
  children: ReactNode
}

export function AuthShell({ step, eyebrow, title, description, children }: AuthShellProps) {
  return (
    <div className="relative min-h-[calc(100vh-68px)] overflow-hidden bg-paper-grain">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-50 [mask-image:linear-gradient(to_bottom,black,transparent_62%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-32 top-20 h-80 w-80 rounded-full bg-[#b7dcc7]/30 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-24 bottom-0 h-80 w-80 rounded-full bg-[#e8d5b6]/35 blur-3xl"
      />

      <div className="relative mx-auto w-full max-w-6xl px-5 py-8 sm:px-8 sm:py-12 lg:px-12 xl:px-16">
        <div className="hero-rise grid overflow-hidden rounded-[26px] border border-ink/10 bg-surface shadow-[0_44px_110px_-64px_rgba(18,37,28,0.62)] xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <aside className="relative hidden overflow-hidden bg-ink-deep p-7 text-[#f4f1e8] sm:p-9 xl:block xl:p-11">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-[#2f8f6d]/30 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-24 -left-20 h-56 w-56 rounded-full bg-[#6fd4ae]/10 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 bg-ledger-grid opacity-60 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_74%)]"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#7ed7b1]/60 to-transparent"
            />

            <div className="relative flex h-full flex-col">
              <div className="flex items-center justify-between gap-3">
                <p className="eyebrow flex items-center gap-2.5 text-[#9fe0c2]">
                  <span className="h-px w-6 bg-[#7ed7b1]/50" aria-hidden="true" />
                  {step}
                </p>
                <span className="rounded-full border border-white/10 bg-white/[0.045] px-2.5 py-1 font-mono text-[9.5px] font-bold uppercase tracking-[0.16em] text-white/45">
                  Phase 3
                </span>
              </div>

              <p className="mt-7 max-w-[15ch] text-balance font-serif text-[2.1rem] font-medium leading-[1.04] tracking-[-0.025em] text-white sm:text-[2.5rem] xl:mt-9 xl:text-[2.65rem]">
                A workspace that shows its work.
              </p>
              <p className="mt-4 max-w-md text-[13.5px] leading-6.5 text-white/55">
                VERITRACE exists to answer one question:{' '}
                <span className="font-semibold text-white/80">
                  does the link actually back the claim?
                </span>{' '}
                Your session keeps that trail attached to you.
              </p>

              <ol className="mt-7 grid gap-3 sm:grid-cols-3 xl:mt-9 xl:grid-cols-1 xl:gap-4">
                {traceBrief.map((item) => (
                  <li
                    key={item.number}
                    className="flex gap-3 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-3 xl:border-0 xl:bg-transparent xl:px-0 xl:py-0"
                  >
                    <span className="mt-0.5 font-mono text-[10px] font-bold tracking-[0.12em] text-[#8ad9b9]">
                      {item.number}
                    </span>
                    <div>
                      <h2 className="text-[12.5px] font-bold text-white">{item.title}</h2>
                      <p className="mt-1 text-[11.5px] leading-5 text-white/48">{item.detail}</p>
                    </div>
                  </li>
                ))}
              </ol>

              <div className="mt-7 xl:mt-auto xl:pt-10">
                <div className="rounded-2xl border border-[#7ed7b1]/15 bg-[#7ed7b1]/[0.055] p-4">
                  <div className="flex items-start gap-3">
                    <ShieldCheck
                      className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]"
                      aria-hidden="true"
                    />
                    <p className="text-[11.5px] leading-5 text-white/55">
                      <span className="font-bold text-white">
                        &ldquo;The link doesn&apos;t back the claim.&rdquo;
                      </span>{' '}
                      Citation verification is the product — not a feature bolted onto a chatbot.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </aside>

          <section className="relative flex flex-col justify-center px-6 py-9 sm:px-10 sm:py-12 xl:px-14">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-ink/10 to-transparent xl:hidden"
            />
            <div className="mx-auto w-full max-w-[25.5rem]">
              <div className="hero-rise mb-7 flex items-center justify-between gap-3 rounded-2xl border border-ink/10 bg-surface/80 px-4 py-3 shadow-[0_18px_40px_-34px_rgba(18,37,28,0.5)] xl:hidden">
                <p className="min-w-0 text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">
                  <span className="text-ink">{step}</span>
                </p>
                <span className="shrink-0 rounded-full border border-brand/15 bg-brand-soft px-2.5 py-1 font-mono text-[9.5px] font-bold uppercase tracking-[0.14em] text-brand">
                  Phase 3
                </span>
              </div>
              <p className="eyebrow text-brand">{eyebrow}</p>
              <h1 className="mt-3 text-balance font-serif text-[2rem] font-medium leading-[1.05] tracking-[-0.03em] text-ink sm:text-[2.35rem]">
                {title}
              </h1>
              <p className="mt-3.5 text-[13.5px] leading-6 text-ink-muted">{description}</p>
              <div className="mt-8">{children}</div>
            </div>
          </section>
        </div>

        <p className="mt-5 text-center text-[11px] leading-5 text-ink-muted/80">
          Session tokens are held for this browser tab only and revoked on sign out.
        </p>
      </div>
    </div>
  )
}

interface PrimaryButtonProps {
  loading: boolean
  loadingLabel: string
  children: ReactNode
}

export function AuthPrimaryButton({ loading, loadingLabel, children }: PrimaryButtonProps) {
  return (
    <button
      type="submit"
      disabled={loading}
      aria-busy={loading}
      className="group inline-flex w-full items-center justify-center gap-2 rounded-xl bg-ink px-5 py-3.5 text-[13px] font-bold text-[#f4f1e8] shadow-[0_18px_38px_-24px_rgba(13,31,23,0.95)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep hover:shadow-[0_22px_42px_-22px_rgba(13,31,23,0.85)] active:translate-y-0 disabled:cursor-wait disabled:translate-y-0 disabled:opacity-65"
    >
      {loading ? (
        <>
          <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
          {loadingLabel}
        </>
      ) : (
        children
      )}
    </button>
  )
}

export function AuthDivider({ children }: { children: ReactNode }) {
  return (
    <div className="my-5 flex items-center gap-3">
      <span className="h-px flex-1 bg-ink/10" aria-hidden="true" />
      <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-ink-muted/70">
        {children}
      </span>
      <span className="h-px flex-1 bg-ink/10" aria-hidden="true" />
    </div>
  )
}

export function AuthErrorBanner({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="mt-5 flex items-start gap-2.5 rounded-xl border border-[#c96860]/25 bg-[#fbe9e7] px-3.5 py-3 text-[12px] font-semibold leading-5 text-[#8c2d27]"
    >
      <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#c96860]/15">
        <span className="h-1.5 w-1.5 rounded-full bg-[#c96860]" aria-hidden="true" />
      </span>
      <span>{message}</span>
    </div>
  )
}

export function PasswordChecks({ password }: { password: string }) {
  const checks = [
    { label: 'At least 8 characters', passed: password.length >= 8 },
    { label: 'Includes a non-space character', passed: password.trim().length > 0 },
  ]

  return (
    <ul className="mt-3 grid gap-1.5 sm:grid-cols-2" aria-label="Password requirements">
      {checks.map((check) => (
        <li
          key={check.label}
          className={`flex items-center gap-1.5 text-[10.5px] font-semibold transition-colors duration-200 ${
            check.passed ? 'text-brand' : 'text-ink-muted/65'
          }`}
        >
          <CircleCheck
            className={`h-3 w-3 ${check.passed ? 'opacity-100' : 'opacity-35'}`}
            aria-hidden="true"
          />
          <span>
            {check.label}
            <span className="sr-only">{check.passed ? ' — met' : ' — not met yet'}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
