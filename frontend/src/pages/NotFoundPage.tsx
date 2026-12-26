import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <div className="relative flex min-h-[calc(100vh-68px)] items-center overflow-hidden bg-paper-grain">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-paper-dots opacity-50 [mask-image:linear-gradient(to_bottom,black,transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-24 top-10 h-72 w-72 rounded-full bg-[#b7dcc7]/30 blur-3xl"
      />

      <div className="hero-rise relative mx-auto w-full max-w-3xl px-5 py-20 sm:px-8 lg:px-12 xl:px-16">
        <p className="eyebrow flex items-center gap-3 text-brand">
          <span className="h-px w-7 bg-brand/50" aria-hidden="true" />
          404 · Off the trace
        </p>

        <div className="mt-6 flex flex-col gap-5 sm:flex-row sm:items-start sm:gap-7">
          <span
            aria-hidden="true"
            className="select-none font-serif text-[5.25rem] font-medium leading-[0.8] tracking-[-0.05em] text-ink/10 sm:text-[6.5rem]"
          >
            404
          </span>
          <div>
            <h1 className="text-balance font-serif text-4xl font-medium leading-[1.05] tracking-[-0.03em] text-ink sm:text-5xl">
              This page hasn&apos;t been charted yet.
            </h1>
            <p className="mt-5 max-w-lg text-[15px] leading-7 text-ink-muted">
              The address you followed does not exist in this workspace. Check the link, or head
              back to the overview to keep tracing.
            </p>
            <Link
              to="/"
              className="group mt-8 inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2.5 text-[13px] font-bold text-[#f4f1e8] shadow-[0_16px_34px_-22px_rgba(13,31,23,0.9)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep active:translate-y-0"
            >
              <ArrowLeft
                className="h-4 w-4 transition-transform duration-200 group-hover:-translate-x-0.5"
                aria-hidden="true"
              />
              Back to overview
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
