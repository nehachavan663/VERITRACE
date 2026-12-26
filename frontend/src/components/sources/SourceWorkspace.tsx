import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  ArrowUpRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  ExternalLink,
  FileText,
  Globe2,
  History,
  Link2,
  ListTree,
  LoaderCircle,
  LockKeyhole,
  Quote,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'

import { useAuth } from '@/auth/authContext'
import { ApiRequestError, fetchSource, listSources, submitSource } from '@/lib/api'
import type {
  SourceDetail,
  SourceStatus,
  SourceSummary,
  SubmitSourceResult,
} from '@/types/sources'

interface SourceNotice {
  tone: 'success' | 'info' | 'warning'
  title: string
  body: string
}

interface StatusPresentation {
  label: string
  badgeClass: string
  dotClass: string
}

const STATUS_PRESENTATION: Record<SourceStatus, StatusPresentation> = {
  EXTRACTED: {
    label: 'Extracted',
    badgeClass: 'border-[#1e9b70]/25 bg-[#e4f3eb] text-[#0d5a41]',
    dotClass: 'bg-[#1e9b70]',
  },
  PARTIALLY_EXTRACTED: {
    label: 'Partially extracted',
    badgeClass: 'border-[#a97835]/30 bg-[#f7efdf] text-[#76511d]',
    dotClass: 'bg-[#b7823d]',
  },
  BLOCKED: {
    label: 'Blocked',
    badgeClass: 'border-[#b34b42]/25 bg-[#fbeceb] text-[#8c2d27]',
    dotClass: 'bg-[#b34b42]',
  },
  UNSUPPORTED: {
    label: 'Unsupported',
    badgeClass: 'border-[#a97835]/30 bg-[#f4ead8] text-[#76511d]',
    dotClass: 'bg-[#b7823d]',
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
  FETCHING: {
    label: 'Fetching',
    badgeClass: 'border-brand/20 bg-brand-soft text-brand-deep',
    dotClass: 'bg-brand',
  },
}

const READABLE_STATUSES = new Set<SourceStatus>(['EXTRACTED', 'PARTIALLY_EXTRACTED'])

function isReadable(status: SourceStatus): boolean {
  return READABLE_STATUSES.has(status)
}

function formatDate(value: string | null, options?: Intl.DateTimeFormatOptions): string | null {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(
    undefined,
    options ?? { dateStyle: 'medium' },
  ).format(date)
}

function formatTimestamp(value: string | null): string | null {
  return formatDate(value, { dateStyle: 'medium', timeStyle: 'short' })
}

function contentTypeLabel(value: string | null): string | null {
  if (!value) return null
  if (value === 'text/html') return 'HTML page'
  if (value === 'application/pdf') return 'PDF document'
  return value
}

function describeSourceError(error: unknown): string {
  if (!(error instanceof ApiRequestError)) {
    return 'Something went wrong while ingesting this URL. Please try again.'
  }
  if (error.code === 'network_error') {
    return 'We could not reach the VERITRACE API. Check your connection, then try again.'
  }
  if (error.status === 401) {
    return 'Your session has expired. Sign out and sign in again to continue.'
  }
  if (error.status === 422) {
    const detail = error.details.find((item) => item.field.split('.').at(-1) === 'url')
    if (detail) {
      return detail.message.replace(/^Value error,\s*/i, '')
    }
  }
  return error.message
}

function noticeForResult(result: SubmitSourceResult): SourceNotice {
  const { source, created } = result
  if (!created) {
    if (isReadable(source.status)) {
      return {
        tone: 'info',
        title: 'Already in your workspace.',
        body: 'This URL was ingested before, so we reopened the saved extraction instead of fetching it again.',
      }
    }
    return {
      tone: 'warning',
      title: 'Source already recorded.',
      body:
        source.error_message ??
        'This URL is already saved without extracted text. Try a different public source.',
    }
  }
  if (source.status === 'EXTRACTED') {
    const passages = source.chunks.length
    return {
      tone: 'success',
      title: 'Source extracted.',
      body: `${passages} ordered ${passages === 1 ? 'passage is' : 'passages are'} ready for citation checking.`,
    }
  }
  if (source.status === 'PARTIALLY_EXTRACTED') {
    return {
      tone: 'warning',
      title: 'Source partially extracted.',
      body:
        source.error_message ??
        'Some parts of this document had no readable text. The readable passages were saved.',
    }
  }
  return {
    tone: 'warning',
    title: 'Source could not be read.',
    body: source.error_message ?? 'No readable text was saved for this URL.',
  }
}

function StatusBadge({ status }: { status: SourceStatus }) {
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

function SourceSkeleton({ label }: { label: string }) {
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
    <div className="rounded-2xl border border-[#b34b42]/20 bg-[#fbeceb]/70 p-4">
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

function MetadataItem({
  label,
  value,
  mono = false,
}: {
  label: string
  value: string | null
  mono?: boolean
}) {
  if (!value) return null
  return (
    <div className="min-w-0">
      <dt className="text-[9.5px] font-bold uppercase tracking-[0.18em] text-ink-muted/75">
        {label}
      </dt>
      <dd
        className={`mt-1 break-words text-[12px] font-semibold text-ink ${
          mono ? 'font-mono text-[11px]' : ''
        }`}
      >
        {value}
      </dd>
    </div>
  )
}

function SourceDetailPanel({ source }: { source: SourceDetail }) {
  const [isExpanded, setIsExpanded] = useState(false)
  const meta = STATUS_PRESENTATION[source.status]
  const title = source.title?.trim() || source.domain
  const extractedText = source.extracted_text ?? ''
  const hasLongText = extractedText.length > 1_100
  const previewText =
    hasLongText && !isExpanded ? `${extractedText.slice(0, 1_100).trimEnd()}…` : extractedText
  const sourceUrl = source.final_url ?? source.normalized_url
  const published = formatDate(source.published_date)
  const fetched = formatTimestamp(source.fetched_at)
  const extracted = formatTimestamp(source.extracted_at)
  const hash = source.content_hash ? source.content_hash.slice(0, 12) : null

  return (
    <article
      aria-labelledby={`source-title-${source.id}`}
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
              <Globe2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">{source.domain}</span>
            </p>
            <StatusBadge status={source.status} />
          </div>
          <h3
            id={`source-title-${source.id}`}
            className="mt-3 max-w-3xl text-balance font-serif text-[1.55rem] font-medium leading-[1.12] tracking-[-0.015em] text-ink sm:text-[1.85rem]"
          >
            {title}
          </h3>
          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <a
              href={sourceUrl}
              target="_blank"
              rel="noreferrer"
              className="group inline-flex max-w-full items-center gap-1.5 rounded-lg border border-ink/12 bg-paper/70 px-3 py-1.5 text-[11.5px] font-bold text-ink transition-all duration-200 hover:border-ink/25 hover:bg-surface"
            >
              <ExternalLink className="h-3.5 w-3.5 shrink-0 text-brand" aria-hidden="true" />
              <span className="truncate">{sourceUrl}</span>
              <ArrowUpRight
                className="h-3 w-3 shrink-0 text-ink-muted transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
            {source.canonical_url && source.canonical_url !== sourceUrl && (
              <span className="text-[11px] text-ink-muted">
                Canonical: <span className="font-semibold">{source.canonical_url}</span>
              </span>
            )}
          </div>
        </div>
      </header>

      <div className="space-y-6 px-5 py-5 sm:px-6 sm:py-6">
        {(source.error_message || meta.label === 'Failed' || meta.label === 'Blocked') && (
          <div
            role={isReadable(source.status) ? 'status' : 'alert'}
            className={`rounded-2xl border p-4 ${
              isReadable(source.status)
                ? 'border-[#a97835]/25 bg-[#f7efdf]/80 text-[#76511d]'
                : 'border-[#b34b42]/20 bg-[#fbeceb]/70 text-[#8c2d27]'
            }`}
          >
            <div className="flex items-start gap-3">
              {isReadable(source.status) ? (
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              ) : (
                <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              <div className="min-w-0">
                <p className="text-[12.5px] font-bold">
                  {isReadable(source.status)
                    ? 'Partial extraction'
                    : `Source ${STATUS_PRESENTATION[source.status].label.toLowerCase()}`}
                </p>
                <p className="mt-1 text-[12px] leading-5 opacity-85">
                  {source.error_message ??
                    'No readable text was saved. Try another public page or PDF.'}
                </p>
              </div>
            </div>
          </div>
        )}

        <dl className="grid grid-cols-2 gap-x-5 gap-y-4 border-y border-ink/10 py-5 sm:grid-cols-3">
          <MetadataItem label="Author" value={source.author} />
          <MetadataItem label="Published" value={published} />
          <MetadataItem label="Language" value={source.language?.toUpperCase() ?? null} />
          <MetadataItem label="Content type" value={contentTypeLabel(source.content_type)} />
          <MetadataItem
            label="Pages"
            value={source.page_count !== null ? String(source.page_count) : null}
          />
          <MetadataItem label="Site" value={source.site_name} />
          <MetadataItem label="Fetched" value={fetched} />
          <MetadataItem label="Extracted" value={extracted} />
          <MetadataItem label="Text hash" value={hash} mono />
        </dl>

        {extractedText ? (
          <section aria-labelledby={`source-content-heading-${source.id}`}>
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="eyebrow flex items-center gap-2 text-brand">
                  <Quote className="h-3.5 w-3.5" aria-hidden="true" />
                  Readable text
                </p>
                <h4
                  id={`source-content-heading-${source.id}`}
                  className="mt-2 font-serif text-[1.25rem] font-medium tracking-[-0.01em] text-ink"
                >
                  Extracted content preview
                </h4>
              </div>
              <span className="rounded-full border border-ink/10 bg-paper/70 px-2.5 py-1 font-mono text-[10px] font-bold text-ink-muted">
                {extractedText.length.toLocaleString()} chars · {source.chunks.length}{' '}
                {source.chunks.length === 1 ? 'passage' : 'passages'}
              </span>
            </div>
            <div className="relative mt-3 rounded-2xl border border-ink/10 bg-paper/55 p-4 sm:p-5">
              <p className="whitespace-pre-wrap text-[13px] leading-6.5 text-ink-soft">
                {previewText}
              </p>
              {hasLongText && !isExpanded && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 bottom-0 h-16 rounded-b-2xl bg-gradient-to-t from-[#f7f4eb] to-transparent"
                />
              )}
            </div>
            {hasLongText && (
              <button
                type="button"
                onClick={() => setIsExpanded((value) => !value)}
                aria-expanded={isExpanded}
                className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-ink/12 bg-surface px-3 py-1.5 text-[11.5px] font-bold text-ink transition-all duration-200 hover:border-ink/25 hover:bg-paper/60"
              >
                {isExpanded ? 'Show shorter preview' : 'Show full extracted text'}
              </button>
            )}
          </section>
        ) : (
          <div className="rounded-2xl border border-dashed border-ink/15 bg-paper/40 p-5 text-center">
            <FileText className="mx-auto h-6 w-6 text-ink-muted/60" aria-hidden="true" />
            <p className="mt-2 text-[12.5px] font-bold text-ink">No readable text saved</p>
            <p className="mx-auto mt-1 max-w-md text-[12px] leading-5 text-ink-muted">
              VERITRACE only keeps text it could actually extract. Nothing is invented for a page it
              could not read.
            </p>
          </div>
        )}

        {source.chunks.length > 0 && (
          <section aria-labelledby={`source-chunks-heading-${source.id}`}>
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="eyebrow flex items-center gap-2 text-brand">
                  <ListTree className="h-3.5 w-3.5" aria-hidden="true" />
                  Passage chunks
                </p>
                <h4
                  id={`source-chunks-heading-${source.id}`}
                  className="mt-2 font-serif text-[1.25rem] font-medium tracking-[-0.01em] text-ink"
                >
                  Ordered evidence passages
                </h4>
              </div>
              <p className="text-[11px] text-ink-muted">
                Sentence-aware chunks with source offsets{source.page_count ? ' and page references' : ''}.
              </p>
            </div>
            <ol className="mt-3 max-h-[26rem] space-y-2.5 overflow-y-auto pr-1">
              {source.chunks.map((chunk) => (
                <li
                  key={chunk.id}
                  className="rounded-2xl border border-ink/10 bg-surface/85 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-mono text-[10px] font-bold uppercase tracking-[0.12em] text-brand">
                      Passage {chunk.chunk_index + 1}
                    </p>
                    <p className="flex flex-wrap items-center gap-1.5 text-[10px] font-semibold text-ink-muted">
                      {chunk.page_start !== null && (
                        <span className="rounded-full border border-brand/15 bg-brand-soft/70 px-2 py-0.5 text-brand-deep">
                          {chunk.page_start === chunk.page_end
                            ? `Page ${chunk.page_start}`
                            : `Pages ${chunk.page_start}–${chunk.page_end ?? chunk.page_start}`}
                        </span>
                      )}
                      <span>
                        chars {chunk.char_start.toLocaleString()}–{chunk.char_end.toLocaleString()}
                      </span>
                    </p>
                  </div>
                  <p className="mt-2.5 whitespace-pre-wrap text-[12.5px] leading-6 text-ink-soft">
                    {chunk.text}
                  </p>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </article>
  )
}

function HistoryRow({
  source,
  selected,
  onSelect,
}: {
  source: SourceSummary
  selected: boolean
  onSelect: (id: string) => void
}) {
  const title = source.title?.trim() || source.domain
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(source.id)}
        aria-pressed={selected}
        className={`group w-full rounded-2xl border p-3.5 text-left transition-all duration-200 ${
          selected
            ? 'border-brand/25 bg-surface shadow-[0_16px_36px_-32px_rgba(18,37,28,0.75)]'
            : 'border-transparent bg-transparent hover:border-ink/10 hover:bg-surface/70'
        }`}
      >
        <div className="flex items-start justify-between gap-2.5">
          <div className="min-w-0">
            <p className="line-clamp-2 text-[12.5px] font-bold leading-[1.35] text-ink">
              {title}
            </p>
            <p className="mt-1 truncate text-[10.5px] font-semibold text-ink-muted">
              {source.domain}
            </p>
          </div>
          <StatusBadge status={source.status} />
        </div>
        <div className="mt-2.5 flex items-center justify-between gap-2 text-[10px] text-ink-muted">
          <span>{formatDate(source.created_at) ?? 'Recent'}</span>
          <span className="inline-flex items-center gap-1 font-semibold">
            {isReadable(source.status) ? 'View passages' : 'View details'}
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

export function SourceWorkspace() {
  const { token, user } = useAuth()
  const queryClient = useQueryClient()
  const [url, setUrl] = useState('')
  const [urlError, setUrlError] = useState<string | null>(null)
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [notice, setNotice] = useState<SourceNotice | null>(null)

  const listKey = ['sources', token] as const
  const sourcesQuery = useQuery({
    queryKey: listKey,
    queryFn: ({ signal }) => {
      if (!token) throw new Error('Authentication required.')
      return listSources(token, { limit: 50, offset: 0 }, signal)
    },
    enabled: Boolean(token),
  })

  const selectedId = chosenId ?? sourcesQuery.data?.items[0]?.id ?? null

  const detailQuery = useQuery({
    queryKey: ['source', token, selectedId] as const,
    queryFn: () => {
      if (!token || !selectedId) throw new Error('Select a source.')
      return fetchSource(token, selectedId)
    },
    enabled: Boolean(token && selectedId),
  })

  const submit = useMutation({
    mutationFn: (candidate: string) => {
      if (!token) throw new Error('Authentication required.')
      return submitSource(token, candidate)
    },
    onSuccess: (result) => {
      queryClient.setQueryData(['source', token, result.source.id], result.source)
      setChosenId(result.source.id)
      setUrl('')
      setUrlError(null)
      setNotice(noticeForResult(result))
      void queryClient.invalidateQueries({ queryKey: ['sources', token] })
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submit.isPending) return
    const candidate = url.trim()
    if (!candidate) {
      setUrlError('Enter a URL to ingest.')
      return
    }
    const scheme = /^[A-Za-z][A-Za-z0-9+.-]*:/.exec(candidate)
    if (scheme && !/^https?:\/\//i.test(candidate)) {
      setUrlError('Only http:// and https:// URLs are supported.')
      return
    }
    setUrlError(null)
    submit.mutate(candidate)
  }

  const items = sourcesQuery.data?.items ?? []
  const selectedSource = detailQuery.data
  const submitError = submit.isError ? describeSourceError(submit.error) : null
  const isIngesting = submit.isPending

  if (!token || !user) return null

  return (
    <section
      id="sources"
      aria-labelledby="sources-heading"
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
              Source ingestion · Live
            </p>
            <h2
              id="sources-heading"
              className="mt-3 max-w-2xl text-balance font-serif text-[2rem] font-medium leading-[1.05] tracking-[-0.025em] text-white sm:text-[2.35rem]"
            >
              Bring the link in. Keep only what it actually says.
            </h2>
            <p className="mt-3 max-w-2xl text-[13px] leading-6 text-white/55">
              Submit a public webpage or PDF. VERITRACE blocks private networks, follows safe
              redirects, extracts readable text, and splits it into ordered passages for citation
              checks.
            </p>
          </div>
          <ul className="grid gap-2 rounded-2xl border border-white/10 bg-white/[0.045] p-4 text-[11.5px] leading-5 text-white/60">
            <li className="flex items-start gap-2.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              SSRF-guarded fetch with per-redirect checks and size limits.
            </li>
            <li className="flex items-start gap-2.5">
              <FileText className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              HTML article extraction and text-based PDF parsing with page references.
            </li>
            <li className="flex items-start gap-2.5">
              <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0 text-[#9fe0c2]" aria-hidden="true" />
              Sources stay private to this account and deduplicate by normalized URL.
            </li>
          </ul>
        </div>
      </div>

      <div className="p-5 sm:p-7">
        <form onSubmit={handleSubmit} noValidate aria-label="Submit a source URL">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <label
                htmlFor="source-url"
                className="text-[12px] font-bold uppercase tracking-[0.16em] text-ink"
              >
                Source URL
              </label>
              <p id="source-url-help" className="mt-1 text-[11.5px] leading-5 text-ink-muted">
                Public http(s) webpages and PDFs only. Localhost, private networks, and cloud
                metadata endpoints are blocked.
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-brand/15 bg-brand-soft/70 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.1em] text-brand-deep">
              <Link2 className="h-3 w-3" aria-hidden="true" />
              No JavaScript execution
            </span>
          </div>

          <div className="mt-3 flex flex-col gap-2.5 sm:flex-row">
            <div className="relative min-w-0 flex-1">
              <Link2
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted/70"
                aria-hidden="true"
              />
              <input
                id="source-url"
                name="url"
                type="text"
                inputMode="url"
                autoComplete="url"
                spellCheck={false}
                placeholder="https://example.com/report"
                value={url}
                onChange={(event) => {
                  setUrl(event.target.value)
                  if (urlError) setUrlError(null)
                  if (submit.isError) submit.reset()
                }}
                disabled={isIngesting}
                aria-invalid={urlError || submitError ? 'true' : 'false'}
                aria-describedby={
                  urlError
                    ? 'source-url-error source-url-help'
                    : submitError
                      ? 'source-submit-error source-url-help'
                      : 'source-url-help'
                }
                className={`h-12 w-full rounded-xl border bg-surface/90 pl-10 pr-4 text-[13px] font-medium text-ink outline-none transition-all duration-200 placeholder:text-ink-muted/50 focus:border-brand focus:ring-2 focus:ring-brand/15 disabled:cursor-wait disabled:opacity-65 ${
                  urlError ? 'border-[#b34b42]/60 focus:border-[#b34b42] focus:ring-[#b34b42]/12' : 'border-ink/15'
                }`}
              />
            </div>
            <button
              type="submit"
              disabled={isIngesting}
              aria-busy={isIngesting}
              className="group inline-flex h-12 shrink-0 items-center justify-center gap-2 rounded-xl bg-ink px-5 text-[12.5px] font-bold text-[#f4f1e8] shadow-[0_18px_38px_-24px_rgba(13,31,23,0.9)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-deep active:translate-y-0 disabled:cursor-wait disabled:opacity-65 disabled:hover:translate-y-0"
            >
              {isIngesting ? (
                <>
                  <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Ingesting…
                </>
              ) : (
                <>
                  Ingest source
                  <ArrowRight
                    className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </>
              )}
            </button>
          </div>

          {urlError && (
            <p
              id="source-url-error"
              role="alert"
              className="mt-2.5 flex items-center gap-1.5 text-[11.5px] font-semibold text-[#8c2d27]"
            >
              <CircleAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {urlError}
            </p>
          )}

          {submitError && (
            <div id="source-submit-error" role="alert" className="mt-3">
              <ErrorPanel title="URL could not be submitted" message={submitError} />
            </div>
          )}

          {isIngesting && (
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
                  <p className="text-[12.5px] font-bold text-ink">Ingesting source…</p>
                  <p className="mt-1 text-[11.5px] leading-5 text-ink-muted">
                    Validating the URL, fetching safely, extracting readable text, and chunking
                    passages. PDFs with only scanned images are reported as unsupported.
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
            aria-labelledby="source-history-heading"
            className="rounded-[20px] border border-ink/10 bg-paper/45 p-3.5 lg:sticky lg:top-24"
          >
            <div className="flex items-center justify-between gap-2 px-1.5 pb-3 pt-1">
              <div>
                <p className="eyebrow flex items-center gap-2 text-brand">
                  <History className="h-3.5 w-3.5" aria-hidden="true" />
                  Library
                </p>
                <h3
                  id="source-history-heading"
                  className="mt-1.5 font-serif text-[1.2rem] font-medium text-ink"
                >
                  Previous sources
                </h3>
              </div>
              {sourcesQuery.data && (
                <span className="rounded-full border border-ink/10 bg-surface/80 px-2.5 py-1 font-mono text-[10px] font-bold text-ink-muted">
                  {sourcesQuery.data.total}
                </span>
              )}
            </div>

            {sourcesQuery.isPending && <SourceSkeleton label="Loading saved sources" />}

            {sourcesQuery.isError && (
              <ErrorPanel
                title="Could not load your sources"
                message={describeSourceError(sourcesQuery.error)}
                onRetry={() => {
                  void sourcesQuery.refetch()
                }}
                retryLabel="Reload sources"
              />
            )}

            {sourcesQuery.isSuccess && items.length === 0 && (
              <div className="rounded-2xl border border-dashed border-ink/15 bg-surface/55 px-4 py-7 text-center">
                <Clock3 className="mx-auto h-5 w-5 text-ink-muted/60" aria-hidden="true" />
                <p className="mt-2.5 text-[12.5px] font-bold text-ink">No sources yet</p>
                <p className="mx-auto mt-1 max-w-[15rem] text-[11.5px] leading-5 text-ink-muted">
                  Paste a public webpage or PDF above. Extracted passages will appear here.
                </p>
              </div>
            )}

            {sourcesQuery.isSuccess && items.length > 0 && (
              <ul aria-label="Previous sources" className="max-h-[28rem] space-y-1 overflow-y-auto pr-0.5">
                {items.map((item) => (
                  <HistoryRow
                    key={item.id}
                    source={item}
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
            {!selectedId && sourcesQuery.isSuccess && (
              <div className="rounded-[22px] border border-dashed border-ink/15 bg-surface/45 px-6 py-12 text-center">
                <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-brand/15 bg-brand-soft/70 text-brand">
                  <FileText className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 font-serif text-[1.45rem] font-medium tracking-[-0.015em] text-ink">
                  Your extracted sources will be readable here.
                </h3>
                <p className="mx-auto mt-2 max-w-md text-[12.5px] leading-6 text-ink-muted">
                  Submit a cited URL to fetch its public content safely, strip away navigation and
                  boilerplate, and preview the exact passages available for verification.
                </p>
              </div>
            )}

            {selectedId && detailQuery.isPending && (
              <div className="rounded-[22px] border border-ink/10 bg-surface/80 p-6">
                <SourceSkeleton label="Loading source details" />
              </div>
            )}

            {selectedId && detailQuery.isError && (
              <ErrorPanel
                title="Could not load this source"
                message={describeSourceError(detailQuery.error)}
                onRetry={() => {
                  void detailQuery.refetch()
                }}
                retryLabel="Reload source"
              />
            )}

            {selectedSource && <SourceDetailPanel key={selectedSource.id} source={selectedSource} />}
          </div>
        </div>
      </div>
    </section>
  )
}
