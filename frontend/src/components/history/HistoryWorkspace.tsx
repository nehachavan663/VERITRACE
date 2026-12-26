import { useEffect, useState } from 'react'
import { ExternalLink, LoaderCircle, RefreshCw, Trash2 } from 'lucide-react'

import { useAuth } from '@/auth/authContext'
import { ApiRequestError, deleteResearch, deleteVerification, fetchResearch, fetchVerification, listResearch, listVerifications } from '@/lib/api'
import { groupResearchSources } from '@/lib/researchSources'
import type { ResearchDetail, ResearchSummary } from '@/types/research'
import type { VerificationDetail, VerificationSummary } from '@/types/verification'

type Tab = 'verifications' | 'research'

function fmtDate(v: string) {
  const d = new Date(v); return Number.isNaN(d.getTime()) ? 'Unknown' : d.toLocaleString()
}

function verdictTone(verdict: string) {
  switch (verdict) {
    case 'SUPPORTED': return 'border-emerald-200 bg-emerald-50 text-emerald-800'
    case 'CONTRADICTED': return 'border-rose-200 bg-rose-50 text-rose-800'
    case 'UNSUPPORTED': return 'border-amber-200 bg-amber-50 text-amber-800'
    default: return 'border-slate-200 bg-slate-50 text-slate-700'
  }
}

export function HistoryWorkspace() {
  const { token } = useAuth()
  const [tab, setTab] = useState<Tab>('verifications')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [verifications, setVerifications] = useState<VerificationSummary[]>([])
  const [research, setResearch] = useState<ResearchSummary[]>([])
  const [selectedVerification, setSelectedVerification] = useState<VerificationDetail | null>(null)
  const [selectedResearch, setSelectedResearch] = useState<ResearchDetail | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  useEffect(() => {
    if (!token) return
    const authToken = token
    let cancelled = false
    async function load() {
      setLoading(true)
      setError(null)
      try {
        const [v, r] = await Promise.all([listVerifications(authToken, { limit: 20 }), listResearch(authToken, { limit: 20 })])
        if (cancelled) return
        setVerifications(v.items)
        setResearch(r.items)
      } catch (err) {
        if (cancelled) return
        setError(err instanceof ApiRequestError ? err.message : 'Could not load history.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void load()
    return () => { cancelled = true }
  }, [token])

  async function reload() {
    if (!token) return
    const authToken = token
    setLoading(true); setError(null)
    try {
      const [v, r] = await Promise.all([listVerifications(authToken, { limit: 20 }), listResearch(authToken, { limit: 20 })])
      setVerifications(v.items); setResearch(r.items)
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : 'Could not load history.')
    } finally { setLoading(false) }
  }

  async function openVerification(id: string) {
    if (!token) return
    setBusyId(id); setError(null)
    try { setSelectedResearch(null); setSelectedVerification(await fetchVerification(token, id)) }
    catch (err) { setError(err instanceof ApiRequestError ? err.message : 'Could not open report.') }
    finally { setBusyId(null) }
  }
  async function openResearch(id: string) {
    if (!token) return
    setBusyId(id); setError(null)
    try { setSelectedVerification(null); setSelectedResearch(await fetchResearch(token, id)) }
    catch (err) { setError(err instanceof ApiRequestError ? err.message : 'Could not open report.') }
    finally { setBusyId(null) }
  }
  async function removeVerification(id: string) {
    if (!token) return
    setBusyId(id); setError(null)
    try { await deleteVerification(token, id); setVerifications((s) => s.filter((x) => x.id !== id)); if (selectedVerification?.id === id) setSelectedVerification(null) }
    catch (err) { setError(err instanceof ApiRequestError ? err.message : 'Could not delete.') }
    finally { setBusyId(null) }
  }
  async function removeResearch(id: string) {
    if (!token) return
    setBusyId(id); setError(null)
    try { await deleteResearch(token, id); setResearch((s) => s.filter((x) => x.id !== id)); if (selectedResearch?.id === id) setSelectedResearch(null) }
    catch (err) { setError(err instanceof ApiRequestError ? err.message : 'Could not delete.') }
    finally { setBusyId(null) }
  }

  return (
    <section className="rounded-[24px] border border-ink/10 bg-surface/75 p-6 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)] sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="eyebrow text-brand">Phase 7 · History & reports</p>
          <h2 className="mt-3 font-serif text-[2rem] font-medium tracking-[-0.02em] text-ink">History & reports</h2>
          <p className="mt-3 max-w-2xl text-[14px] leading-7 text-ink-muted">Review previous verification and research sessions, reopen evidence, and delete your own reports.</p>
        </div>
        <button onClick={() => void reload()} className="inline-flex items-center gap-2 rounded-lg border border-ink/12 bg-white/70 px-3 py-2 text-[12px] font-semibold text-ink hover:bg-white">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" /> Refresh
        </button>
      </div>

      <div className="mt-6 flex gap-2">
        {(['verifications', 'research'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`rounded-lg px-3 py-2 text-[12px] font-bold ${tab === t ? 'bg-ink text-[#f4f1e8]' : 'border border-ink/10 bg-white/70 text-ink'}`}>
            {t === 'verifications' ? 'Verification sessions' : 'Research sessions'}
          </button>
        ))}
      </div>

      {error && <div className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">{error}</div>}
      {loading && <div className="mt-6 flex items-center gap-2 text-[13px] text-ink-muted"><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading history…</div>}

      {!loading && tab === 'verifications' && (
        <div className="mt-6 space-y-3">
          {verifications.length === 0 ? <p className="text-[14px] text-ink-muted">No verification sessions yet.</p> : verifications.map((item) => (
            <div key={item.id} className="rounded-xl border border-ink/10 bg-white/70 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-[13px] font-semibold text-ink">{item.answer_preview || 'Verification session'}</p>
                  <p className="mt-1 text-[12px] text-ink-muted">{fmtDate(item.created_at)} · {item.status} · {item.claim_count} claims</p>
                </div>
                <div className="flex gap-2">
                  <button onClick={() => void openVerification(item.id)} disabled={busyId === item.id} className="rounded-lg border border-ink/10 px-3 py-2 text-[12px] font-semibold text-ink hover:bg-surface disabled:opacity-60">Open</button>
                  <button onClick={() => void removeVerification(item.id)} disabled={busyId === item.id} className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-2 text-[12px] font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-60"><Trash2 className="h-3.5 w-3.5" aria-hidden="true" />Delete</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {!loading && tab === 'research' && (
        <div className="mt-6 space-y-3">
          {research.length === 0 ? <p className="text-[14px] text-ink-muted">No research sessions yet.</p> : research.map((item) => (
            <div key={item.id} className="rounded-xl border border-ink/10 bg-white/70 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-[13px] font-semibold text-ink">{item.question}</p>
                  <p className="mt-1 text-[12px] text-ink-muted">{fmtDate(item.created_at)} · {item.status}</p>
                </div>
                <div className="flex gap-2">
                  <button onClick={() => void openResearch(item.id)} disabled={busyId === item.id} className="rounded-lg border border-ink/10 px-3 py-2 text-[12px] font-semibold text-ink hover:bg-surface disabled:opacity-60">Open</button>
                  <button onClick={() => void removeResearch(item.id)} disabled={busyId === item.id} className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-2 text-[12px] font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-60"><Trash2 className="h-3.5 w-3.5" aria-hidden="true" />Delete</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {selectedVerification && (
        <div className="mt-8 rounded-2xl border border-ink/10 bg-white/70 p-5">
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Verification report</p>
          <p className="mt-2 text-[13px] leading-6 text-ink-muted">{selectedVerification.original_text}</p>
          <div className="mt-4 space-y-4">
            {selectedVerification.claim_verifications.map((cv) => (
              <article key={cv.id} className="rounded-xl border border-ink/10 bg-surface/60 p-4">
                <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-bold ${verdictTone(cv.verdict)}`}>{cv.verdict.replace('_', ' ')}</span>
                <p className="mt-2 text-[12px] text-ink-muted" title="AI model's reported confidence. Not a calibrated probability or guarantee of correctness.">Model-reported confidence: {(cv.confidence * 100).toFixed(0)}%</p>
                <p className="mt-3 text-[14px] font-medium leading-7 text-ink">{cv.claim_text}</p>
                <p className="mt-2 text-[13px] leading-6 text-ink-muted">{cv.explanation}</p>
                {cv.evidence_passages.map((ep) => (
                  <div key={ep.id} className="mt-2 rounded-lg border border-ink/8 bg-white/80 px-3 py-3">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-ink-muted">{ep.stance} · Evidence from page</p>
                    <p className="mt-1 text-[12px] text-ink-muted">{ep.source_title || ep.source_url}</p>
                    {ep.quote_text && <p className="mt-2 text-[12px] leading-6 text-ink">“{ep.quote_text}”</p>}
                    {ep.provenance?.type === 'quoted_source_mentioned' && ep.provenance.mentioned_source_name && (
                      <p className="mt-2 text-[11px] leading-5 text-ink-muted">Page attributes this statement to {ep.provenance.mentioned_source_name} (as stated on this page).</p>
                    )}
                    <a href={ep.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[12px] text-brand-deep underline decoration-brand/30 underline-offset-2">{ep.source_url} <ExternalLink className="h-3 w-3" aria-hidden="true" /></a>
                  </div>
                ))}
              </article>
            ))}
          </div>
        </div>
      )}

      {selectedResearch && (
        <div className="mt-8 rounded-2xl border border-ink/10 bg-white/70 p-5">
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Research report</p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[12px]">
            <span className="rounded-full border border-ink/10 bg-surface px-2.5 py-1 font-semibold text-ink">Research: {selectedResearch.status}</span>
            {selectedResearch.verification && (
              <span className={`rounded-full border px-2.5 py-1 font-semibold ${selectedResearch.verification.status === 'FAILED' ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-ink/10 bg-surface text-ink'}`}>Verification: {selectedResearch.verification.status}</span>
            )}
          </div>
          <p className="mt-3 text-[14px] font-medium text-ink">{selectedResearch.question}</p>
          {selectedResearch.draft_answer && <p className="mt-3 whitespace-pre-wrap text-[13px] leading-7 text-ink-muted">{selectedResearch.draft_answer}</p>}
          {selectedResearch.source_urls.length > 0 && (() => {
            const { cited, retrievedNotCited } = groupResearchSources(selectedResearch.source_urls, selectedResearch.draft_answer)
            return (
              <div className="mt-4 space-y-3">
                <div>
                  <p className="text-[12px] font-semibold text-ink">Cited sources</p>
                  {cited.length === 0 ? <p className="mt-1 text-[12px] text-ink-muted">No ingested sources were cited by draft markers.</p> : (
                    <div className="mt-1 space-y-1">
                      {cited.map(({ index, url }) => (<a key={`cited-${index}-${url}`} href={url} target="_blank" rel="noreferrer" className="block text-[12px] text-brand-deep underline decoration-brand/30 underline-offset-2 break-all">[{index}] {url}</a>))}
                    </div>
                  )}
                </div>
                {retrievedNotCited.length > 0 && (
                  <div>
                    <p className="text-[12px] font-semibold text-ink">Retrieved sources (not cited)</p>
                    <p className="mt-1 text-[12px] text-ink-muted">Retrieved and ingested, but not referenced by citation markers in the draft.</p>
                    <div className="mt-1 space-y-1">
                      {retrievedNotCited.map(({ index, url }) => (<a key={`retrieved-${index}-${url}`} href={url} target="_blank" rel="noreferrer" className="block text-[12px] text-brand-deep underline decoration-brand/30 underline-offset-2 break-all">[{index}] {url}</a>))}
                    </div>
                  </div>
                )}
              </div>
            )
          })()}

          {selectedResearch.verification?.status === 'FAILED' && (
            <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">
              <p className="font-semibold">Verification failed</p>
              <p className="mt-1">{selectedResearch.verification.error_message || 'The verification stage did not complete successfully.'}</p>
              {selectedResearch.verification.error_code && <p className="mt-1 text-[12px] text-rose-700/80">Code: {selectedResearch.verification.error_code}</p>}
            </div>
          )}

          {selectedResearch.verification && selectedResearch.verification.claim_verifications.length === 0 && (
            <p className="mt-4 text-[13px] leading-6 text-ink-muted">
              {selectedResearch.verification.status === 'FAILED'
                ? 'No claim verdicts were produced because verification failed.'
                : 'No claims were extracted for verification.'}
            </p>
          )}

          {selectedResearch.verification && selectedResearch.verification.claim_verifications.length > 0 && (
            <div className="mt-4 space-y-4">
              {selectedResearch.verification.claim_verifications.map((cv) => (
                <article key={cv.id} className="rounded-xl border border-ink/10 bg-surface/60 p-4">
                  <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-bold ${verdictTone(cv.verdict)}`}>{cv.verdict.replace('_', ' ')}</span>
                  <p className="mt-2 text-[12px] text-ink-muted" title="AI model's reported confidence. Not a calibrated probability or guarantee of correctness.">Model-reported confidence: {(cv.confidence * 100).toFixed(0)}%</p>
                  <p className="mt-3 text-[14px] font-medium leading-7 text-ink">{cv.claim_text}</p>
                  <p className="mt-2 text-[13px] leading-6 text-ink-muted">{cv.explanation}</p>
                  {cv.evidence_passages.map((ep) => (
                    <div key={ep.id} className="mt-2 rounded-lg border border-ink/8 bg-white/80 px-3 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-ink-muted">{ep.stance} · Evidence from page</p>
                      <p className="mt-1 text-[12px] text-ink-muted">{ep.source_title || ep.source_url}</p>
                      {ep.quote_text && <p className="mt-2 text-[12px] leading-6 text-ink">“{ep.quote_text}”</p>}
                      {ep.provenance?.type === 'quoted_source_mentioned' && ep.provenance.mentioned_source_name && (
                        <p className="mt-2 text-[11px] leading-5 text-ink-muted">Page attributes this statement to {ep.provenance.mentioned_source_name} (as stated on this page).</p>
                      )}
                      <a href={ep.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[12px] text-brand-deep underline decoration-brand/30 underline-offset-2">{ep.source_url} <ExternalLink className="h-3 w-3" aria-hidden="true" /></a>
                    </div>
                  ))}
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
