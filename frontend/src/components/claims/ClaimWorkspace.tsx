import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  FileText,
  History,
  Link2,
  ListTree,
  LoaderCircle,
  Quote,
  RefreshCw,
  SearchCheck,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'

import { useAuth } from '@/auth/authContext'
import { ApiRequestError, fetchAnswer, listAnswers, submitAnswer } from '@/lib/api'
import type {
  AnswerDetail,
  AnswerStatus,
  AnswerSummary,
  Claim,
  ClaimCitation,
  CitationStatus,
} from '@/types/claims'

const MAX_ANSWER_CHARS = 20_000

interface ClaimNotice {
  tone: 'success' | 'info' | 'warning'
  title: string
  body: string
}

interface StatusPresentation {
  label: string
  badgeClass: string
  dotClass: string
}

const STATUS_PRESENTATION: Record<AnswerStatus, StatusPresentation> = {
  EXTRACTED: {
    label: 'Extracted',
    badgeClass: 'border-[#1e9b70]/25 bg-[#e4f3eb] text-[#0d5a41]',
    dotClass: 'bg-[#1e9b70]',
  },
  FAILED: {
    label: 'Failed',
    badgeClass: 'border-[#b34b42]/25 bg-[#fbeceb] text-[#8c2d27]',
    dotClass: 'bg-[#b34b42]',
  },
  PENDING: {
    label: 'Pending',
    badgeClass: 'border-ink/12 bg-paper text-ink-muted',
    dotClass: 'bg-ink-muted/60',
  },
  EXTRACTING: {
    label: 'Extracting',
    badgeClass: 'border-brand/20 bg-brand-soft text-brand-deep',
    dotClass: 'bg-brand',
  },
}

const CITATION_PRESENTATION: Record<
  CitationStatus,
  { label: string; badgeClass: string; description: string }
> = {
  EXPLICIT: {
    label: 'Cited',
    badgeClass: 'border-[#1e9b70]/25 bg-[#e4f3eb] text-[#0d5a41]',
    description: 'A citation marker from the original sentence is attached.',
  },
  AMBIGUOUS: {
    label: 'Ambiguous citation',
    badgeClass: 'border-[#a97835]/30 bg-[#f7efdf] text-[#76511d]',
    description: 'A citation appears inside the sentence, so its attachment is flagged.',
  },
  NONE: {
    label: 'Uncited',
    badgeClass: 'border-ink/12 bg-paper text-ink-muted',
    description: 'No citation marker appeared in the original sentence.',
  },
}

function formatDate(value: string | null, options?: Intl.DateTimeFormatOptions): string | null {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(undefined, options ?? { dateStyle: 'medium' }).format(date)
}

function formatTimestamp(value: string | null): string | null {
  return formatDate(value, { dateStyle: 'medium', timeStyle: 'short' })
}

function isHttpUrl(value: string): boolean {
  return /^https?:\/\//i.test(value)
}

function truncateUrl(value: string): string {
  return value.length > 72 ? `${value.slice(0, 69)}…` : value
}

function describeClaimError(error: unknown): string {
  if (!(error instanceof ApiRequestError)) {
    return 'Something went wrong while extracting claims. Please try again.'
  }
  if (error.code === 'network_error') {
    return 'We could not reach the VERITRACE API. Check your connection, then try again.'
  }
  if (error.status === 401) {
    return 'Your session has expired. Sign out and sign in again to continue.'
  }
  if (error.status === 422) {
    const detail = error.details.find((item) => item.field.split('.').at(-1) === 'text')
    if (detail) {
      return detail.message.replace(/^Value error,\s*/i, '')
    }
  }
  return error.message
}

function noticeForResult(answer: AnswerDetail): ClaimNotice {
  if (answer.status === 'EXTRACTED') {
    const claimLabel = answer.claim_count === 1 ? 'atomic claim' : 'atomic claims'
    const excluded = answer.non_verifiable_statements.length
    return {
      tone: 'success',
      title: 'Claims extracted.',
      body:
        excluded > 0
          ? `${answer.claim_count} ${claimLabel} saved in order. ${excluded} non-verifiable ${
              excluded === 1 ? 'statement was' : 'statements were'
            } separated out.`
          : `${answer.claim_count} ${claimLabel} saved in order with the original citation mapping.`,
    }
  }
  return {
    tone: 'warning',
    title: 'Claim extraction failed.',
    body:
      answer.error_message ??
      'No claims were saved for this answer. Check the provider configuration and try again.',
  }
}

function StatusBadge({ status }: { status: AnswerStatus }) {
  const meta = STATUS_PRESENTATION[status]
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.1em] ${meta.badgeClass}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dotClass}`} aria-hidden="true" />
      {meta.label}
    </span>
  )
}

function ClaimSkeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}</span>
      <div className="h-4 w-1/2 animate-pulse rounded-full bg-ink/10" aria-hidden="true" />
      <div className="h-3 w-4/5 animate-pulse rounded-full bg-ink/8" aria-hidden="true" />
      <div className="h-24 w-full animate-pulse rounded-2xl bg-ink/6" aria-hidden="true" />
    </div>
  )
}

function ErrorPanel({
  title,
  message,
  onRetry,
  retryLabel,
}: {
  title: string
  message: string
  onRetry?: () => void
  retryLabel?: string
}) {
  return (
    <div
      role={onRetry ? 'alert' : undefined}
      className="rounded-2xl border border-[#b34b42]/20 bg-[#fbeceb]/70 p-4"
    >
      <div className="flex items-start gap-3">
        <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#8c2d27]" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-[12.5px] font-bold text-[#8c2d27]">{title}</p>
          <p className="mt-1 text-[12px] leading-5 text-[#8c2d27]/80">{message}</p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-[#b34b42]/25 bg-surface/80 px-3 py-1.5 text-[11px] font-bold text-[#8c2d27] transition-colors duration-200 hover:bg-surface"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              {retryLabel ?? 'Try again'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

function CitationChip({ citation }: { citation: ClaimCitation }) {
  const isAmbiguous = citation.association_status === 'AMBIGUOUS'
  const sourceUrl = citation.source_url
  return (
    <li
      className={`rounded-xl border p-2.5 ${
        isAmbiguous
          ? 'border-[#a97835]/30 bg-[#f7efdf]/75'
          : 'border-ink/10 bg-paper/55'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        {citation.marker_type === 'url' && sourceUrl && isHttpUrl(sourceUrl) ? (
          <a
            href={sourceUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-w-0 items-center gap-1.5 rounded-md border border-ink/12 bg-surface/80 px-2 py-1 font-mono text-[10.5px] font-bold text-ink transition-colors duration-200 hover:border-brand/30 hover:text-brand-deep"
            title={sourceUrl}
          >
            <Link2 className="h-3 w-3 shrink-0 text-brand" aria-hidden="true" />
            <span className="truncate">{truncateUrl(sourceUrl)}</span>
          </a>
        ) : (
          <span className="inline-flex shrink-0 items-center rounded-md border border-ink/12 bg-surface/85 px-2 py-1 font-mono text-[10.5px] font-bold text-ink">
            {citation.marker}
          </span>
        )}

        {citation.marker_type !== 'url' &&
          (sourceUrl ? (
            isHttpUrl(sourceUrl) ? (
              <a
                href={sourceUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex min-w-0 items-center gap-1 text-[11px] font-semibold text-brand-deep underline decoration-brand/30 underline-offset-2 transition-colors hover:text-brand"
                title={sourceUrl}
              >
                <span className="truncate">{truncateUrl(sourceUrl)}</span>
              </a>
            ) : (
              <span className="truncate text-[11px] font-semibold text-ink-muted">
                {sourceUrl}
              </span>
            )
          ) : (
            <span className="text-[10.5px] font-semibold text-ink-muted">
              No matching URL in the answer
            </span>
          ))}

        {isAmbiguous && (
          <span className="inline-flex items-center gap-1 rounded-full border border-[#a97835]/35 bg-[#f4ead8] px-2 py-0.5 text-[9.5px] font-bold uppercase tracking-[0.1em] text-[#76511d]">
            <TriangleAlert className="h-3 w-3" aria-hidden="true" />
            Ambiguous association
          </span>
        )}
      </div>

      {isAmbiguous && citation.ambiguity_reason && (
        <p className="mt-1.5 text-[11px] leading-5 text-[#76511d]/85">{citation.ambiguity_reason}</p>
      )}
    </li>
  )
}

function ClaimCard({ claim }: { claim: Claim }) {
  const citationMeta = CITATION_PRESENTATION[claim.citation_status]
  return (
    <li className="rounded-2xl border border-ink/10 bg-surface/85 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <p className="flex items-center gap-2 font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-brand">
          <ListTree className="h-3.5 w-3.5" aria-hidden="true" />
          Claim {claim.claim_index + 1}
        </p>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.1em] ${citationMeta.badgeClass}`}
          title={citationMeta.description}
        >
          {claim.citation_status === 'AMBIGUOUS' ? (
            <TriangleAlert className="h-3 w-3" aria-hidden="true" />
          ) : claim.citation_status === 'EXPLICIT' ? (
            <Link2 className="h-3 w-3" aria-hidden="true" />
          ) : (
            <CircleAlert className="h-3 w-3" aria-hidden="true" />
          )}
          {citationMeta.label}
        </span>
      </div>

      <p className="mt-3 text-[13.5px] leading-6.5 font-semibold text-ink">{claim.text}</p>

      <p className="mt-3 text-[10.5px] leading-5 text-ink-muted">
        Sentence {claim.sentence_index + 1} · chars {claim.char_start.toLocaleString()}–
        {claim.char_end.toLocaleString()}
      </p>

      {claim.citations.length > 0 ? (
        <ul aria-label={`Citations for claim ${claim.claim_index + 1}`} className="mt-3 space-y-2">
          {claim.citations.map((citation) => (
            <CitationChip key={citation.id} citation={citation} />
          ))}
        </ul>
      ) : (
        <p className="mt-3 rounded-xl border border-dashed border-ink/15 bg-paper/45 px-3 py-2.5 text-[11.5px] leading-5 text-ink-muted">
          Uncited: the original sentence did not contain a citation marker or URL.
        </p>
      )}
    </li>
  )
}

function AnswerDetailPanel({ answer }: { answer: AnswerDetail }) {
  const created = formatTimestamp(answer.created_at)
  const extracted = formatTimestamp(answer.extracted_at)
  const extractedCount = answer.claim_count
  const nonVerifiable = answer.non_verifiable_statements

  return (
    <article
      aria-labelledby={`answer-title-${answer.id}`}
      className="overflow-hidden rounded-[22px] border border-ink/10 bg-surface/85 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)]"
    >
      <header className="relative border-b border-ink/10 px-5 py-5 sm:px-6 sm:py-6">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-20 h-48 w-48 rounded-full bg-[#b7dcc7]/25 blur-3xl"
        />
        <div className="relative">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex min-w-0 items-center gap-2 text-[10.5px] font-bold uppercase tracking-[0.18em] text-brand">
              <Quote className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Answer extraction
            </p>
            <StatusBadge status={answer.status} />
          </div>
          <h3
            id={`answer-title-${answer.id}`}
            className="mt-3 max-w-2xl text-balance font-serif text-[1.55rem] font-medium leading-[1.12] tracking-[-0.015em] text-ink sm:text-[1.85rem]"
          >
            {answer.status === 'EXTRACTED'
              ? `${extractedCount} ${extractedCount === 1 ? 'atomic claim' : 'atomic claims'} extracted`
              : answer.status === 'FAILED'
                ? 'Extraction did not complete'
                : 'Extraction in progress'}
          </h3>
          <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-semibold text-ink-muted">
            {created && (
              <span className="inline-flex items-center gap-1.5">
                <Clock3 className="h-3.5 w-3.5" aria-hidden="true" />
                Submitted {created}
              </span>
            )}
            {extracted && (
              <span className="inline-flex items-center gap-1.5">
                <CircleCheck className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
                Extracted {extracted}
              </span>
            )}
            {answer.provider && answer.model && (
              <span className="rounded-full border border-ink/10 bg-paper/70 px-2 py-0.5 font-mono text-[9.5px] font-bold uppercase tracking-[0.1em]">
                {answer.provider} · {answer.model}
              </span>
            )}
          </p>
        </div>
      </header>

      <div className="space-y-6 px-5 py-5 sm:px-6 sm:py-6">
        {answer.status === 'FAILED' && (
          <div
            role="alert"
            className="rounded-2xl border border-[#b34b42]/20 bg-[#fbeceb]/70 p-4 text-[#8c2d27]"
          >
            <div className="flex items-start gap-3">
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-[12.5px] font-bold">No claims were saved for this answer.</p>
                <p className="mt-1 text-[12px] leading-5 opacity-85">
                  {answer.error_message ??
                    'The extraction provider did not return a usable result. Try again when the provider is available.'}
                </p>
                {answer.error_code && (
                  <p className="mt-1.5 font-mono text-[10px] font-bold uppercase tracking-[0.1em] opacity-70">
                    Failure code: {answer.error_code}
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        <section aria-labelledby={`original-answer-heading-${answer.id}`}>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="eyebrow flex items-center gap-2 text-brand">
                <Quote className="h-3.5 w-3.5" aria-hidden="true" />
                Original answer
              </p>
              <h4
                id={`original-answer-heading-${answer.id}`}
                className="mt-2 font-serif text-[1.25rem] font-medium tracking-[-0.01em] text-ink"
              >
                Preserved exactly as submitted
              </h4>
            </div>
            <span className="rounded-full border border-ink/10 bg-paper/70 px-2.5 py-1 font-mono text-[10px] font-bold text-ink-muted">
              {answer.original_text.length.toLocaleString()} chars
            </span>
          </div>
          <div className="mt-3 rounded-2xl border border-ink/10 bg-paper/55 p-4 sm:p-5">
            <p className="whitespace-pre-wrap text-[13px] leading-6.5 text-ink-soft">
              {answer.original_text}
            </p>
          </div>
        </section>

        {answer.status === 'EXTRACTED' && (
          <section aria-labelledby={`claims-heading-${answer.id}`}>
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="eyebrow flex items-center gap-2 text-brand">
                  <ListTree className="h-3.5 w-3.5" aria-hidden="true" />
                  Atomic claims
                </p>
                <h4
                  id={`claims-heading-${answer.id}`}
                  className="mt-2 font-serif text-[1.25rem] font-medium tracking-[-0.01em] text-ink"
                >
                  Ordered factual claims
                </h4>
              </div>
              <p className="text-[11px] text-ink-muted">
                Original citation markers and links stay attached to each claim.
              </p>
            </div>

            {answer.claims.length > 0 ? (
              <ol aria-label="Extracted claims" className="mt-3 space-y-3">
                {answer.claims.map((claim) => (
                  <ClaimCard key={claim.id} claim={claim} />
                ))}
              </ol>
            ) : (
              <div className="mt-3 rounded-2xl border border-dashed border-ink/15 bg-paper/40 p-5 text-center">
                <FileText className="mx-auto h-6 w-6 text-ink-muted/60" aria-hidden="true" />
                <p className="mt-2 text-[12.5px] font-bold text-ink">No factual claims found</p>
                <p className="mx-auto mt-1 max-w-md text-[12px] leading-5 text-ink-muted">
                  Every sentence was classified as non-verifiable, so nothing was sent forward as a
                  claim.
                </p>
              </div>
            )}
          </section>
        )}

        {nonVerifiable.length > 0 && (
          <section aria-labelledby={`non-verifiable-heading-${answer.id}`}>
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="eyebrow flex items-center gap-2 text-ink-muted">
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  Not claims
                </p>
                <h4
                  id={`non-verifiable-heading-${answer.id}`}
                  className="mt-2 font-serif text-[1.2rem] font-medium tracking-[-0.01em] text-ink"
                >
                  Non-verifiable statements
                </h4>
              </div>
              <p className="text-[11px] text-ink-muted">
                Opinions, greetings, and questions are excluded from factual checks.
              </p>
            </div>
            <ul className="mt-3 space-y-2">
              {nonVerifiable.map((statement, index) => (
                <li
                  key={`${statement.sentence_index}-${statement.char_start}-${index}`}
                  className="rounded-2xl border border-ink/10 bg-paper/45 p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[12.5px] font-semibold text-ink-soft">{statement.text}</p>
                    <span className="rounded-full border border-ink/10 bg-surface/80 px-2.5 py-0.5 text-[9.5px] font-bold uppercase tracking-[0.1em] text-ink-muted">
                      {statement.reason}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[10.5px] text-ink-muted">
                    Sentence {statement.sentence_index + 1} · chars{' '}
                    {statement.char_start.toLocaleString()}–{statement.char_end.toLocaleString()}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </article>
  )
}

function HistoryRow({
  answer,
  selected,
  onSelect,
}: {
  answer: AnswerSummary
  selected: boolean
  onSelect: (id: string) => void
}) {
  const meta = STATUS_PRESENTATION[answer.status]
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(answer.id)}
        aria-pressed={selected}
        className={`group w-full rounded-2xl border p-3.5 text-left transition-all duration-200 ${
          selected
            ? 'border-brand/25 bg-surface shadow-[0_16px_36px_-32px_rgba(18,37,28,0.75)]'
            : 'border-transparent bg-transparent hover:border-ink/10 hover:bg-surface/70'
        }`}
      >
        <div className="flex items-start justify-between gap-2.5">
          <p className="line-clamp-2 min-w-0 text-[12.5px] font-bold leading-[1.4] text-ink">
            {answer.text_preview || 'Untitled answer'}
          </p>
          <StatusBadge status={answer.status} />
        </div>
        <div className="mt-2.5 flex items-center justify-between gap-2 text-[10px] text-ink-muted">
          <span>
            {formatDate(answer.created_at) ?? 'Recent'} · {answer.claim_count}{' '}
            {answer.claim_count === 1 ? 'claim' : 'claims'}
          </span>
          <span className="inline-flex items-center gap-1 font-semibold">
            {meta.label === 'Extracted' ? 'View claims' : 'View details'}
            <ArrowRight
              className="h-3 w-3 transition-transform duration-200 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </span>
        </div>
      </button>
    </li>
  )
}

export function ClaimWorkspace() {
  const { token, user } = useAuth()
  const queryClient = useQueryClient()
  const [answerText, setAnswerText] = useState('')
  const [answerError, setAnswerError] = useState<string | null>(null)
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [notice, setNotice] = useState<ClaimNotice | null>(null)

  const listKey = ['answers', token] as const
  const answersQuery = useQuery({
    queryKey: listKey,
    queryFn: ({ signal }) => {
      if (!token) throw new Error('Authentication required.')
      return listAnswers(token, { limit: 50, offset: 0 }, signal)
    },
    enabled: Boolean(token),
  })

  const selectedId = chosenId ?? answersQuery.data?.items[0]?.id ?? null

  const detailQuery = useQuery({
    queryKey: ['answer', token, selectedId] as const,
    queryFn: () => {
      if (!token || !selectedId) throw new Error('Select an extraction.')
      return fetchAnswer(token, selectedId)
    },
    enabled: Boolean(token && selectedId),
  })

  const submit = useMutation({
    mutationFn: (candidate: string) => {
      if (!token) throw new Error('Authentication required.')
      return submitAnswer(token, candidate)
    },
    onSuccess: (result) => {
      queryClient.setQueryData(['answer', token, result.id], result)
      setChosenId(result.id)
      setAnswerText('')
      setAnswerError(null)
      setNotice(noticeForResult(result))
      void queryClient.invalidateQueries({ queryKey: ['answers', token] })
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submit.isPending) return
    const trimmed = answerText.trim()
    if (!trimmed) {
      setAnswerError('Paste an answer to extract claims from.')
      return
    }
    if (answerText.length > MAX_ANSWER_CHARS) {
      setAnswerError('Answers are limited to 20,000 characters. Shorten it and try again.')
      return
    }
    setAnswerError(null)
    submit.mutate(answerText)
  }

  const items = answersQuery.data?.items ?? []
  const selectedAnswer = detailQuery.data
  const submitError = submit.isError ? describeClaimError(submit.error) : null
  const isExtracting = submit.isPending
  const characterCount = answerText.length
  const nearLimit = characterCount > MAX_ANSWER_CHARS * 0.9

  if (!token || !user) return null

  return (
    <section
      id="claims"
      aria-labelledby="claims-workspace-heading"
      className="mt-10 scroll-mt-24 overflow-hidden rounded-[26px] border border-ink/10 bg-surface/60 shadow-[0_28px_70px_-56px_rgba(18,37,28,0.5)]"
    >
      <div className="relative overflow-hidden border-b border-ink/10 bg-ink-deep px-5 py-6 text-[#f4f1e8] sm:px-7 sm:py-7">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-24 h-64 w-64 rounded-full bg-[#2f8f6d]/30 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-ledger-grid opacity-60 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_72%)]"
        />
        <div className="relative grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,20rem)] xl:items-end">
          <div>
            <p className="eyebrow flex items-center gap-2.5 text-[#9fe0c2]">
              <span className="h-px w-6 bg-[#7ed7b1]/50" aria-hidden="true" />
              Atomic claim extraction · Live
            </p>
            <h2
              id="claims-workspace-heading"
              className="mt-3 max-w-2xl text-balance font-serif text-[2rem] font-medium leading-[1.05] tracking-[-0.025em] text-white sm:text-[2.35rem]"
            >
              Paste an answer. See every claim and citation.
            </h2>
            <p className="mt-3 max-w-2xl text-[13px] leading-6 text-white/55">
              Submit an AI-generated answer. VERITRACE splits it into ordered, atomic factual
              claims, keeps the original wording, and preserves exactly which citation markers and
              URLs came from each sentence.
            </p>
          </div>
          <ul className="grid gap-2 rounded-2xl border border-white/10 bg-white/[0.045] p-4 text-[11.5px] leading-5 text-white/60">
            <li className="flex items-start gap-2.5">
              <SearchCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              Gemini Flash separates compound sentences into atomic claims.
            </li>
            <li className="flex items-start gap-2.5">
              <Link2 className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              Citations are mapped from your original text, never generated by AI.
            </li>
            <li className="flex items-start gap-2.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              Uncited and ambiguous claims are flagged explicitly for review.
            </li>
          </ul>
        </div>
      </div>

      <div className="p-5 sm:p-7">
        <form onSubmit={handleSubmit} noValidate aria-label="Submit an answer for claim extraction">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <label
                htmlFor="answer-text"
                className="text-[12px] font-bold uppercase tracking-[0.16em] text-ink"
              >
                AI-generated answer
              </label>
              <p id="answer-text-help" className="mt-1 text-[11.5px] leading-5 text-ink-muted">
                Paste the full answer. Inline citation markers like [1] and reference URLs are
                preserved from your original text.
              </p>
            </div>
            <span
              className={`rounded-full border px-2.5 py-1 font-mono text-[10px] font-bold ${
                nearLimit
                  ? 'border-[#a97835]/30 bg-[#f7efdf] text-[#76511d]'
                  : 'border-ink/10 bg-paper/70 text-ink-muted'
              }`}
            >
              {characterCount.toLocaleString()} / {MAX_ANSWER_CHARS.toLocaleString()}
            </span>
          </div>

          <div className="mt-3 rounded-2xl border border-ink/12 bg-surface/90 p-1.5 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/15">
            <textarea
              id="answer-text"
              name="text"
              rows={7}
              maxLength={MAX_ANSWER_CHARS}
              spellCheck={false}
              placeholder="Example: Apple was founded in 1976 [1]. It is headquartered in Cupertino, California [2]."
              value={answerText}
              onChange={(event) => {
                setAnswerText(event.target.value)
                if (answerError) setAnswerError(null)
                if (submit.isError) submit.reset()
              }}
              disabled={isExtracting}
              aria-invalid={answerError || submitError ? 'true' : 'false'}
              aria-describedby={
                answerError
                  ? 'answer-text-error answer-text-help'
                  : submitError
                    ? 'answer-submit-error answer-text-help'
                    : 'answer-text-help'
              }
              className="min-h-[10.5rem] w-full resize-y rounded-xl bg-transparent px-3 py-2.5 text-[13px] leading-6.5 text-ink outline-none placeholder:text-ink-muted/50 disabled:cursor-wait disabled:opacity-65"
            />
          </div>

          {answerError && (
            <p
              id="answer-text-error"
              role="alert"
              className="mt-2.5 flex items-center gap-1.5 text-[11.5px] font-semibold text-[#8c2d27]"
            >
              <CircleAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {answerError}
            </p>
          )}

          {submitError && (
            <div id="answer-submit-error" className="mt-3">
              <ErrorPanel title="Answer could not be submitted" message={submitError} />
            </div>
          )}

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-md text-[11px] leading-5 text-ink-muted">
              The submitted answer is stored only for your account. Extraction does not assign
              verdicts or fetch evidence yet.
            </p>
            <button
              type="submit"
              disabled={isExtracting}
              aria-busy={isExtracting}
              className="group inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-ink px-5 text-[12.5px] font-bold text-[#f4f1e8] shadow-[0_18px_38px_-24px_rgba(13,31,23,0.9)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep active:translate-y-0 disabled:cursor-wait disabled:opacity-65 disabled:hover:translate-y-0"
            >
              {isExtracting ? (
                <>
                  <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Extracting…
                </>
              ) : (
                <>
                  Extract claims
                  <ArrowRight
                    className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </>
              )}
            </button>
          </div>

          {isExtracting && (
            <div
              role="status"
              aria-live="polite"
              className="mt-4 rounded-2xl border border-brand/15 bg-brand-soft/45 p-4"
            >
              <div className="flex items-start gap-3">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-brand/15 bg-surface text-brand">
                  <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-[12.5px] font-bold text-ink">Extracting atomic claims…</p>
                  <p className="mt-1 text-[11.5px] leading-5 text-ink-muted">
                    Gemini Flash is splitting compound sentences while citations stay mapped from
                    your original answer. Large answers can take a little longer.
                  </p>
                  <div
                    aria-hidden="true"
                    className="mt-3 h-1.5 overflow-hidden rounded-full bg-brand/10"
                  >
                    <span className="status-bar-run block h-full w-2/3 rounded-full bg-gradient-to-r from-[#3a9b7a] via-[#8bd6b7] to-[#3a9b7a] bg-[length:200%_100%]" />
                  </div>
                </div>
              </div>
            </div>
          )}
        </form>

        {notice && (
          <div
            role={notice.tone === 'warning' ? 'alert' : 'status'}
            className={`mt-4 flex items-start gap-3 rounded-2xl border p-4 ${
              notice.tone === 'success'
                ? 'border-[#1e9b70]/25 bg-[#e4f3eb] text-[#0d5a41]'
                : notice.tone === 'warning'
                  ? 'border-[#a97835]/30 bg-[#f7efdf] text-[#76511d]'
                  : 'border-ink/10 bg-paper/70 text-ink-soft'
            }`}
          >
            {notice.tone === 'success' ? (
              <CircleCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            ) : notice.tone === 'warning' ? (
              <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <History className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            <div className="min-w-0">
              <p className="text-[12.5px] font-bold">{notice.title}</p>
              <p className="mt-1 text-[12px] leading-5 opacity-80">{notice.body}</p>
            </div>
          </div>
        )}

        <div className="mt-7 grid gap-6 lg:grid-cols-[minmax(0,17.5rem)_minmax(0,1fr)] lg:items-start">
          <section
            aria-labelledby="answer-history-heading"
            className="rounded-[20px] border border-ink/10 bg-paper/45 p-3.5 lg:sticky lg:top-24"
          >
            <div className="flex items-center justify-between gap-2 px-1.5 pb-3 pt-1">
              <div>
                <p className="eyebrow flex items-center gap-2 text-brand">
                  <History className="h-3.5 w-3.5" aria-hidden="true" />
                  History
                </p>
                <h3
                  id="answer-history-heading"
                  className="mt-1.5 font-serif text-[1.2rem] font-medium text-ink"
                >
                  Previous extractions
                </h3>
              </div>
              {answersQuery.data && (
                <span className="rounded-full border border-ink/10 bg-surface/80 px-2.5 py-1 font-mono text-[10px] font-bold text-ink-muted">
                  {answersQuery.data.total}
                </span>
              )}
            </div>

            {answersQuery.isPending && <ClaimSkeleton label="Loading saved extractions" />}

            {answersQuery.isError && (
              <ErrorPanel
                title="Could not load your extractions"
                message={describeClaimError(answersQuery.error)}
                onRetry={() => {
                  void answersQuery.refetch()
                }}
                retryLabel="Reload extractions"
              />
            )}

            {answersQuery.isSuccess && items.length === 0 && (
              <div className="rounded-2xl border border-dashed border-ink/15 bg-surface/55 px-4 py-7 text-center">
                <Clock3 className="mx-auto h-5 w-5 text-ink-muted/60" aria-hidden="true" />
                <p className="mt-2.5 text-[12.5px] font-bold text-ink">No answers extracted yet</p>
                <p className="mx-auto mt-1 max-w-[15rem] text-[11.5px] leading-5 text-ink-muted">
                  Paste an AI-generated answer above. Saved extractions will appear here.
                </p>
              </div>
            )}

            {answersQuery.isSuccess && items.length > 0 && (
              <ul
                aria-label="Previous extractions"
                className="max-h-[28rem] space-y-1 overflow-y-auto pr-0.5"
              >
                {items.map((item) => (
                  <HistoryRow
                    key={item.id}
                    answer={item}
                    selected={selectedId === item.id}
                    onSelect={(id) => {
                      setChosenId(id)
                    }}
                  />
                ))}
              </ul>
            )}
          </section>

          <div className="min-w-0">
            {!selectedId && answersQuery.isSuccess && (
              <div className="rounded-[22px] border border-dashed border-ink/15 bg-surface/45 px-6 py-12 text-center">
                <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-brand/15 bg-brand-soft/70 text-brand">
                  <ListTree className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 font-serif text-[1.45rem] font-medium tracking-[-0.015em] text-ink">
                  Your extracted claims will be readable here.
                </h3>
                <p className="mx-auto mt-2 max-w-md text-[12.5px] leading-6 text-ink-muted">
                  Submit an answer to split it into ordered atomic claims, keep its original text,
                  and inspect every citation marker without guessing.
                </p>
              </div>
            )}

            {selectedId && detailQuery.isPending && (
              <div className="rounded-[22px] border border-ink/10 bg-surface/80 p-6">
                <ClaimSkeleton label="Loading extraction details" />
              </div>
            )}

            {selectedId && detailQuery.isError && (
              <ErrorPanel
                title="Could not load this extraction"
                message={describeClaimError(detailQuery.error)}
                onRetry={() => {
                  void detailQuery.refetch()
                }}
                retryLabel="Reload extraction"
              />
            )}

            {selectedAnswer && (
              <AnswerDetailPanel key={selectedAnswer.id} answer={selectedAnswer} />
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
