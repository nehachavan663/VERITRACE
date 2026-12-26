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
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold ${v.tone}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      {v.label}
    </span>
  )
}

function ClaimCard({ item }: { item: ClaimVerification }) {
  const [open, setOpen] = useState(false)
  const v = VERDICTS[item.verdict]
  return (
    <article className="rounded-2xl border border-ink/10 bg-paper/70 p-4 shadow-[0_10px_30px_-28px_rgba(13,31,23,0.45)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Claim {item.claim_index + 1}</p>
          <p className="mt-2 text-[14px] leading-7 text-ink">{item.claim_text}</p>
        </div>
        <VerdictBadge verdict={item.verdict} />
      </div>
      <p className="mt-3 text-[12.5px] leading-6 text-ink-muted">{item.explanation}</p>
      <p className="mt-2 text-[11px] text-ink-muted/80">{v.description}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {(item.citation_summary.citation_urls ?? []).length > 0 ? (
          (item.citation_summary.citation_urls ?? []).map((url) => (
            <a key={url} href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-full border border-ink/10 bg-surface/60 px-2.5 py-1 text-[11px] font-medium text-ink-muted transition hover:border-brand/25 hover:text-brand">
              <ExternalLink className="h-3 w-3" aria-hidden="true" />
              Source
            </a>
          ))
        ) : (
          <span className="text-[11px] text-ink-muted">No citation URL mapped to this claim.</span>
        )}
      </div>
      <button type="button" onClick={() => setOpen((x) => !x)} className="mt-4 inline-flex items-center gap-2 text-[12px] font-bold text-brand-deep hover:text-brand" aria-expanded={open}>
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
        {open ? 'Hide evidence' : 'Inspect evidence'}
      </button>
      {open && (
        <div className="mt-4 space-y-3 border-t border-ink/8 pt-4">
          {item.evidence_passages.length === 0 ? (
            <p className="text-[12px] leading-6 text-ink-muted">No evidence passage was stored for this claim.</p>
          ) : (
            item.evidence_passages.map((ep) => (
              <div key={ep.id} className="rounded-xl border border-ink/8 bg-surface/45 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-ink-muted">
                    {ep.stance === 'SUPPORTS' ? 'Supporting evidence' : ep.stance === 'CONTRADICTS' ? 'Contradictory evidence' : 'Evidence context'}
                  </p>
                  <a href={ep.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[11px] font-medium text-brand hover:underline">
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    {ep.source_title || 'Open source'}
                  </a>
                </div>
                {ep.quote_text && (
                  <blockquote className="mt-2 rounded-lg border-l-2 border-brand/40 bg-brand-soft/30 px-3 py-2 text-[12.5px] leading-6 text-ink">
                    “{ep.quote_text}”
                    <span className="ml-2 text-[10px] font-bold uppercase tracking-[0.12em] text-brand-deep">{ep.quote_verified ? 'quote verified' : 'unverified quote'}</span>
                  </blockquote>
                )}
                <p className="mt-2 whitespace-pre-wrap text-[12px] leading-6 text-ink-muted">{ep.passage_text}</p>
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
    <div className="grid gap-3 sm:grid-cols-4">
      {counts.map((c) => (
        <div key={c.label} className="rounded-xl border border-ink/10 bg-surface/55 px-3 py-3">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-ink-muted">{c.label}</p>
          <p className={`mt-1 text-2xl font-semibold ${c.tone}`}>{c.value}</p>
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
      setError(err instanceof ApiRequestError ? err.message : 'Verification failed.')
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
        <div className="rounded-2xl border border-brand/15 bg-brand-soft/50 px-4 py-3 text-[12px] text-ink-muted">
          <p className="font-bold text-brand-deep">Verdicts are evidence-based</p>
          <p className="mt-1 max-w-xs leading-6">Source credibility is not proof. Every quote is checked against extracted source text.</p>
        </div>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
        <div className="space-y-4">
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
            <div className="flex min-h-[320px] items-center justify-center rounded-2xl border border-dashed border-ink/12 bg-paper/50 px-6 text-center">
              <div>
                <BadgeCheck className="mx-auto h-8 w-8 text-brand/60" aria-hidden="true" />
                <p className="mt-3 text-[14px] font-medium text-ink">No verification selected</p>
                <p className="mt-2 max-w-sm text-[12px] leading-6 text-ink-muted">Run a verification to see claim-level verdicts, evidence, and source links here.</p>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="rounded-2xl border border-ink/10 bg-paper/60 p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-[12px] font-bold uppercase tracking-[0.14em] text-ink-muted">Verification report</p>
                    <p className="mt-1 text-[13px] text-ink-muted">{active.claim_count} claims evaluated</p>
                  </div>
                  <span className="rounded-full border border-ink/10 bg-surface/70 px-2.5 py-1 text-[11px] font-bold text-ink-muted">{active.status}</span>
                </div>
                {active.error_message && <p className="mt-3 rounded-lg bg-[#f9ecea] px-3 py-2 text-[12px] leading-6 text-[#8a2f26]">{active.error_message}</p>}
                <div className="mt-4"><Summary detail={active} /></div>
              </div>
              <div className="space-y-3">
                {active.claim_verifications.map((item) => <ClaimCard key={item.id} item={item} />)}
                {active.claim_verifications.length === 0 && <p className="rounded-xl border border-dashed border-ink/12 px-3 py-4 text-[12px] leading-6 text-ink-muted">No claim verdicts were produced for this session.</p>}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
