interface BrandProps {
  /** "light" renders light text for dark surfaces; "dark" renders dark text for light surfaces. */
  tone?: 'light' | 'dark'
  compact?: boolean
  className?: string
}

export function Brand({ tone = 'dark', compact = false, className = '' }: BrandProps) {
  const onDark = tone === 'light'

  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <span
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-[11px] shadow-sm ${
          onDark ? 'bg-[#f4f1e8] text-ink-deep' : 'bg-ink text-[#f4f1e8]'
        }`}
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
          <path
            d="M5 5.5 12 19l7-13.5"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="17.7" cy="5" r="1.8" fill={onDark ? '#1f8564' : '#6fd4ae'} />
        </svg>
      </span>
      <span className="min-w-0">
        <span
          className={`block text-[15px] font-extrabold leading-none tracking-[0.2em] ${
            onDark ? 'text-white' : 'text-ink'
          }`}
        >
          VERITRACE
        </span>
        {!compact && (
          <span
            className={`mt-1.5 block text-[9.5px] font-semibold uppercase leading-none tracking-[0.23em] ${
              onDark ? 'text-white/45' : 'text-ink-muted'
            }`}
          >
            Evidence, verified.
          </span>
        )}
      </span>
    </div>
  )
}
