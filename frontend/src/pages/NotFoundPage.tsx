import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <div className="mx-auto flex max-w-2xl flex-col items-start px-5 py-20 sm:px-8 lg:px-12 xl:px-16">
      <p className="text-[10.5px] font-bold uppercase tracking-[0.22em] text-brand">404</p>
      <h1 className="mt-4 text-balance font-serif text-4xl font-medium tracking-[-0.03em] text-ink sm:text-5xl">
        This page hasn&apos;t been charted yet.
      </h1>
      <p className="mt-5 max-w-lg text-[15px] leading-7 text-ink-muted">
        The address you followed does not exist in this workspace. The overview is the only route
        live in the foundation build.
      </p>
      <Link
        to="/"
        className="mt-8 inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2.5 text-[13px] font-semibold text-[#f4f1e8] transition-colors hover:bg-brand"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to overview
      </Link>
    </div>
  )
}
