import { CircleAlert } from 'lucide-react'
import type { InputHTMLAttributes, ReactNode } from 'react'

export interface AuthFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  id: string
  label: string
  error?: string
  hint?: ReactNode
  icon?: ReactNode
  trailing?: ReactNode
  labelAction?: ReactNode
}

export function AuthField({
  id,
  label,
  error,
  hint,
  icon,
  trailing,
  labelAction,
  className = '',
  ...inputProps
}: AuthFieldProps) {
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy = error ? errorId : hint ? hintId : undefined
  const hasTrailing = trailing !== undefined && trailing !== null

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label
          htmlFor={id}
          className="text-[11.5px] font-bold tracking-[0.015em] text-ink"
        >
          {label}
        </label>
        {labelAction}
      </div>

      <div className="relative mt-2">
        {icon && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-muted/65"
          >
            {icon}
          </span>
        )}
        <input
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={`peer w-full rounded-xl border bg-paper/55 py-3.5 text-sm font-medium text-ink shadow-[inset_0_1px_0_rgba(255,255,255,0.75)] transition-all duration-200 placeholder:text-ink-muted/45 focus:bg-surface focus:outline-none focus:ring-4 disabled:cursor-not-allowed disabled:opacity-60 ${
            icon ? 'pl-10' : 'pl-4'
          } ${hasTrailing ? 'pr-12' : 'pr-4'} ${
            error
              ? 'border-[#b55249]/60 focus:border-[#b55249] focus:ring-[#c96860]/15'
              : 'border-ink/12 hover:border-ink/25 focus:border-brand/55 focus:ring-brand/12'
          } ${className}`}
          {...inputProps}
        />
        {hasTrailing && (
          <div className="absolute inset-y-0 right-1.5 flex items-center">{trailing}</div>
        )}
      </div>

      {error ? (
        <p
          id={errorId}
          role="alert"
          className="mt-2 flex items-start gap-1.5 text-[11.5px] font-semibold leading-4 text-[#9b3b33]"
        >
          <CircleAlert className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      ) : hint ? (
        <div id={hintId} className="mt-2 text-[11.5px] leading-4.5 text-ink-muted">
          {hint}
        </div>
      ) : null}
    </div>
  )
}
