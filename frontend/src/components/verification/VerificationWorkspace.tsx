import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertCircle,
  BadgeCheck,
  ChevronDown,
  ExternalLink,
  FileSearch,
  LoaderCircle,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
  ShieldX,
} from 'lucide-react'
import { useState } from 'react'

import { useAuth } from '@/auth/authContext'
import { ApiRequestError, fetchVerification, listVerifications, submitVerification } from '@/lib/api'
import type { ClaimVerification, VerificationDetail, VerificationVerdict } from '@/types/verification'

const VERDICTS: Record<
  VerificationVerdict,
  { label: string; tone: string; icon: typeof ShieldCheck; description: string }
> = {
  SUPPORTED: {
    label: 'Supported',
    tone: 'border-[#1e9b70]/25 bg-[#e4f3eb] text-[#0d5a41]',
    icon: ShieldCheck,
    description: 'The cited source provides direct evidence supporting this claim.',
  },
  CONTRADICTED: {
    label: 'Contradicted',
    tone: 'border-[#c45a4d]/25 bg-[#f9ecea] text-[#8a2f26]',
    icon: ShieldX,
    description: 'The cited source provides evidence that conflicts with this claim.',
  },
  UNSUPPORTED: {
    label: 'Unsupported',
    tone: 'border-[#b7791f]/25 bg-[#fbf3df] text-[#7a5312]',
    icon: ShieldAlert,
    description: 'Readable source content was found, but it does not support this claim.',
  },
  INSUFFICIENT_EVIDENCE: {
    label: 'Insufficient evidence',
    tone: 'border-ink/15 bg-surface/70 text-ink-muted',
    icon: ShieldQuestion,
    description: 'The source is inaccessible, incomplete, or lacks enough information to decide.',
  },
}

function VerdictBadge({ verdict }: { verdict: VerificationVerdict }) {
  const v = VERDICTS[verdict]
  const Icon = v.icon
  return (
    <span
      className={`inline-flex w-fit shrink-0 items-center gap-1.5 self-start whitespace-nowrap rounded-full border px-2.5 py-1 text-[11px] font-bold ${v.tone}`}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      {v.label}
    </span>
  )
}

function ClaimCard({ item }: { item: ClaimVerification }) {
  const [open, setOpen] = useState(false)
  const v = VERDICTS[item.verdict]
  return (
    <article className="min-w-0 overflow-hidden rounded-2xl border border-ink/10 bg-paper/70 p-4 shadow-[0_10px_30px_-28px_rgba(13,31,23,0.45)] sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-ink-muted">
            Claim {item.claim_index + 1}
          </p>
          <p className="mt-2 text-[14px] leading-7 text-ink [overflow-wrap:anywhere]">{item.claim_text}</p>
        </div>
        <VerdictBadge verdict={item.verdict} />
      </div>
      <p className="mt-3 text-[13px] leading-6 text-ink-muted [overflow-wrap:anywhere] sm:text-[13.5px]">
        {item.explanation}
      </p>
      <p className="mt-2 text-[11px] leading-5 text-ink-muted/80">{v.description}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {(item.citation_summary.citation_urls ?? []).length > 0 ? (
          (item.citation_summary.citation_urls ?? []).map((url) => (
            <a
              key={url}
              href={url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex max-w-full items-center gap-1 rounded-full border border-ink/10 bg-surface/60 px-2.5 py-1 text-[11px] font-medium text-ink-muted transition hover:border-brand/25 hover:text-brand"
            >
              <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span className="truncate">Source</span>
            </a>
          ))
        ) : (
          <span className="text-[11px] text-ink-muted">No citation URL mapped to this claim.</span>
        )}
      </div>
      <button
        type="button"
        onClick={() => setOpen((x) => !x)}
        className="mt-4 inline-flex items-center gap-2 rounded-md text-[12px] font-bold text-brand-deep transition hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/30"
        aria-expanded={open}
      >
        <ChevronDown
          className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
        {open ? 'Hide evidence' : 'Inspect evidence'}
      </button>
      {open && (
        <div className="mt-4 space-y-3 border-t border-ink/8 pt-4">
          {item.evidence_passages.length === 0 ? (
            <p className="text-[12px] leading-6 text-ink-muted">
              No evidence passage was stored for this claim.
            </p>
          ) : (
            item.evidence_passages.map((ep) => (
              <div
                key={ep.id}
                className="min-w-0 overflow-hidden rounded-xl border border-ink/8 bg-surface/45 p-3 sm:p-3.5"
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-muted sm:text-[11px]">
                    {ep.stance === 'SUPPORTS'
                      ? 'Supporting evidence'
                      : ep.stance === 'CONTRADICTS'
                        ? 'Contradictory evidence'
                        : 'Evidence context'}
                  </p>
                  <a
                    href={ep.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex max-w-full items-center gap-1 self-start text-[11px] font-medium text-brand hover:underline"
                  >
                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                    <span className="max-w-[16rem] truncate sm:max-w-[20rem]">
                      {ep.source_title || 'Open source'}
                    </span>
                  </a>
                </div>
                {ep.quote_text && (
                  <blockquote className="mt-3 rounded-lg border-l-2 border-brand/40 bg-brand-soft/30 px-3 py-2.5 text-[12.5px] leading-6 text-ink">
                    <p className="[overflow-wrap:anywhere]">“{ep.quote_text}”</p>
                    <p className="mt-2 text-[10px] font-bold uppercase tracking-[0.1em] text-brand-deep">
                      {ep.quote_verified ? 'Quote verified' : 'Unverified quote'}
                    </p>
                  </blockquote>
                )}
                <p className="mt-2.5 whitespace-pre-wrap text-[12px] leading-6 text-ink-muted [overflow-wrap:anywhere]">
                  {ep.passage_text}
                </p>
              </div>
            ))
          )}
        </div>
      )}
    </article>
  )
}

function Summary({ detail }: { detail: VerificationDetail }) {
  const counts = [
    { label: 'Supported claims', value: detail.supported_count, tone: 'text-[#0d5a41]' },
    { label: 'Contradicted claims', value: detail.contradicted_count, tone: 'text-[#8a2f26]' },
    { label: 'Unsupported claims', value: detail.unsupported_count, tone: 'text-[#7a5312]' },
    { label: 'Insufficient evidence', value: detail.insufficient_count, tone: 'text-ink-muted' },
  ]
  return (
    <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-4">
      {counts.map((c) => (
        <div
          key={c.label}
          className="min-w-0 rounded-xl border border-ink/10 bg-surface/55 px-3 py-3 sm:px-3.5"
        >
          <p className="text-[10px] font-bold uppercase leading-4 tracking-[0.1em] text-ink-muted [overflow-wrap:anywhere] sm:text-[11px] sm:leading-[1.35] sm:tracking-[0.12em]">
            {c.label}
          </p>
          <p className={`mt-2 text-[1.65rem] font-semibold leading-none tabular-nums sm:text-3xl ${c.tone}`}>
            {c.value}
          </p>
        </div>
      ))}
    </div>
  )
}

export function VerificationWorkspace() {
  const { token } = useAuth()
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const [urlsText, setUrlsText] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const history = useQuery({
    queryKey: ['verifications'],
    queryFn: ({ signal }) => listVerifications(token!, { limit: 20 }, signal),
    enabled: Boolean(token),
  })

  const detail = useQuery({
    queryKey: ['verification', selectedId],
    queryFn: () => fetchVerification(token!, selectedId!),
    enabled: Boolean(token && selectedId),
  })

  function describeError(err: unknown): string {
    if (!(err instanceof ApiRequestError)) return 'Verification failed.'
    if (err.status === 422) {
      const fieldDetail = err.details[0]
      if (fieldDetail?.message) return fieldDetail.message.replace(/^Value error,\s*/i, '')
    }
    return err.message
  }

  const mutation = useMutation({
    mutationFn: async () => {
      const urls = urlsText.split(/\n|,/).map((s) => s.trim()).filter(Boolean)
      return submitVerification(token!, text, urls)
    },
    onSuccess: (data) => {
      setError(null)
      setSelectedId(data.id)
      void queryClient.invalidateQueries({ queryKey: ['verifications'] })
    },
    onError: (err) => {
      setError(describeError(err))
    },
  })

  const active = detail.data ?? mutation.data ?? null

  return (
    <section id="verify" className="mt-10 scroll-mt-8 rounded-[28px] border border-ink/10 bg-surface/72 p-5 shadow-[0_24px_70px_-46px_rgba(13,31,23,0.55)] backdrop-blur-sm sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="eyebrow flex items-center gap-3 text-brand">
            <span className="h-px w-7 bg-brand/50" aria-hidden="true" />
            Phase 5 · Citation verification
          </p>
          <h2 className="mt-4 font-serif text-[2rem] leading-[1.05] tracking-[-0.03em] text-ink sm:text-[2.5rem]">
            Check whether the link actually backs the claim.
          </h2>
          <p className="mt-3 max-w-2xl text-[14px] leading-7 text-ink-muted">
            Paste an AI-generated answer and its cited URLs. VERITRACE extracts atomic claims, retrieves evidence from the cited sources, and labels each claim as supported, contradicted, unsupported, or insufficient evidence.
          </p>
        </div>
        <div className="max-w-full rounded-2xl border border-brand/15 bg-brand-soft/50 px-4 py-3 text-[12px] text-ink-muted sm:max-w-sm">
          <p className="font-bold text-brand-deep">Verdicts are evidence-based</p>
          <p className="mt-1 leading-6">Source credibility is not proof. Every quote is checked against extracted source text.</p>
        </div>
      </div>

      <div className="mt-6 grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
        <div className="min-w-0 space-y-4">
          <label className="block">
            <span className="text-[12px] font-bold uppercase tracking-[0.14em] text-ink-muted">AI answer to verify</span>
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={10} className="mt-2 w-full rounded-2xl border border-ink/12 bg-paper px-4 py-3 text-[14px] leading-7 text-ink outline-none transition focus:border-brand/35 focus:ring-4 focus:ring-brand/10" placeholder="Paste the answer you want to verify..." />
          </label>
          <label className="block">
            <span className="text-[12px] font-bold uppercase tracking-[0.14em] text-ink-muted">Citation URLs (one per line)</span>
            <textarea value={urlsText} onChange={(e) => setUrlsText(e.target.value)} rows={4} className="mt-2 w-full rounded-2xl border border-ink/12 bg-paper px-4 py-3 text-[13px] leading-6 text-ink outline-none transition focus:border-brand/35 focus:ring-4 focus:ring-brand/10" placeholder="https://example.com/source-1" />
          </label>
          {error && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-[#c45a4d]/20 bg-[#f9ecea] px-3 py-3 text-[12px] leading-6 text-[#8a2f26]">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}
          <button type="button" disabled={mutation.isPending || !text.trim()} onClick={() => mutation.mutate()} className="inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2.5 text-[13px] font-bold text-[#f4f1e8] transition hover:bg-brand-deep disabled:cursor-not-allowed disabled:opacity-60">
            {mutation.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileSearch className="h-4 w-4" aria-hidden="true" />}
            {mutation.isPending ? 'Verifying claims…' : 'Verify citations'}
          </button>

          <div className="pt-2">
            <p className="text-[12px] font-bold uppercase tracking-[0.14em] text-ink-muted">Recent verifications</p>
            <div className="mt-3 space-y-2">
              {history.isLoading && <p className="text-[12px] text-ink-muted">Loading history…</p>}
              {(history.data?.items ?? []).map((item) => (
                <button key={item.id} type="button" onClick={() => setSelectedId(item.id)} className={`w-full rounded-xl border px-3 py-3 text-left transition ${selectedId === item.id ? 'border-brand/30 bg-brand-soft/40' : 'border-ink/10 bg-paper/60 hover:border-ink/20'}`}>
                  <div className="flex items-center justify-between gap-3">
                    <p className="truncate text-[12px] font-medium text-ink">{item.answer_preview || 'Verification'}</p>
                    <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-muted">{item.status}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-ink-muted">{item.claim_count} claims · {item.supported_count} supported · {item.contradicted_count} contradicted</p>
                </button>
              ))}
              {!history.isLoading && (history.data?.items.length ?? 0) === 0 && (
                <p className="rounded-xl border border-dashed border-ink/12 px-3 py-4 text-[12px] leading-6 text-ink-muted">No verifications yet. Submit an answer to create the first report.</p>
              )}
            </div>
          </div>
        </div>

        <div className="min-w-0">
          {!active ? (
            <div className="flex min-h-[280px] items-center justify-center rounded-2xl border border-dashed border-ink/12 bg-paper/50 px-5 py-8 text-center sm:min-h-[320px] sm:px-6">
              <div>
                <BadgeCheck className="mx-auto h-8 w-8 text-brand/60" aria-hidden="true" />
                <p className="mt-3 text-[14px] font-medium text-ink">No verification selected</p>
                <p className="mt-2 max-w-sm text-[12px] leading-6 text-ink-muted">
                  Run a verification to see claim-level verdicts, evidence, and source links here.
                </p>
              </div>
            </div>
          ) : (
            <div className="min-w-0 space-y-4">
              <div className="min-w-0 overflow-hidden rounded-2xl border border-ink/10 bg-paper/60 p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-ink-muted sm:text-[12px]">
                      Verification report
                    </p>
                    <p className="mt-1 text-[13px] text-ink-muted">{active.claim_count} claims evaluated</p>
                  </div>
                  <span className="shrink-0 rounded-full border border-ink/10 bg-surface/70 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.1em] text-ink-muted sm:text-[11px]">
                    {active.status}
                  </span>
                </div>
                {active.error_message && (
                  <p className="mt-3 rounded-lg bg-[#f9ecea] px-3 py-2 text-[12px] leading-6 text-[#8a2f26] [overflow-wrap:anywhere]">
                    {active.error_message}
                  </p>
                )}
                <div className="mt-4 min-w-0">
                  <Summary detail={active} />
                </div>
              </div>
              <div className="space-y-3">
                {active.claim_verifications.map((item) => (
                  <ClaimCard key={item.id} item={item} />
                ))}
                {active.claim_verifications.length === 0 && (
                  <p className="rounded-xl border border-dashed border-ink/12 px-3 py-4 text-[12px] leading-6 text-ink-muted">
                    No claim verdicts were produced for this session.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
