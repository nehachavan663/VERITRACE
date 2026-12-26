interface BrandProps {
  /** "light" renders light text for dark surfaces; "dark" renders dark text for light surfaces. */
  tone?: 'light' | 'dark'
  compact?: boolean
  /** Render only the brand mark — useful in tight mobile headers. */
  markOnly?: boolean
  className?: string
}

export function Brand({
  tone = 'dark',
  compact = false,
  markOnly = false,
  className = '',
}: BrandProps) {
  const onDark = tone === 'light'

  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <span
        className={`relative flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-[12px] shadow-[0_8px_20px_-10px_rgba(13,31,23,0.6)] ring-1 ${
          onDark
            ? 'bg-[#f4f1e8] text-ink-deep ring-white/25'
            : 'bg-ink text-[#f4f1e8] ring-ink/15'
        }`}
      >
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute inset-x-0 top-0 h-px ${
            onDark ? 'bg-white/80' : 'bg-white/20'
          }`}
        />
        <svg viewBox="0 0 24 24" className="h-[22px] w-[22px]" aria-hidden="true">
          <path
            d="M4.5 5.5 12 19l7.5-13.5"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M8.3 8.6h7.4"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.2"
            strokeLinecap="round"
            opacity="0.32"
          />
          <circle cx="19.5" cy="5.5" r="2" fill={onDark ? '#1f8564' : '#6fd4ae'} />
        </svg>
      </span>
      {!markOnly && (
        <span className="min-w-0">
          <span
            className={`block text-[15px] font-extrabold leading-none tracking-[0.21em] ${
              onDark ? 'text-white' : 'text-ink'
            }`}
          >
            VERITRACE
          </span>
          {!compact && (
            <span
              className={`mt-1.5 block text-[9px] font-semibold uppercase leading-none tracking-[0.25em] ${
                onDark ? 'text-white/42' : 'text-ink-muted'
              }`}
            >
              Evidence, verified.
            </span>
          )}
        </span>
      )}
    </div>
  )
}
