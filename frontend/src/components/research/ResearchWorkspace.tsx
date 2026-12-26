import { useState } from 'react'
import { AlertCircle, ExternalLink, LoaderCircle, Search } from 'lucide-react'

import { useAuth } from '@/auth/authContext'
import { ApiRequestError, createResearch } from '@/lib/api'
import { groupResearchSources } from '@/lib/researchSources'
import type { ResearchDetail } from '@/types/research'

function verdictTone(verdict: string) {
  switch (verdict) {
    case 'SUPPORTED': return 'border-emerald-200 bg-emerald-50 text-emerald-800'
    case 'CONTRADICTED': return 'border-rose-200 bg-rose-50 text-rose-800'
    case 'UNSUPPORTED': return 'border-amber-200 bg-amber-50 text-amber-800'
    default: return 'border-slate-200 bg-slate-50 text-slate-700'
  }
}

export function ResearchWorkspace() {
  const { token } = useAuth()
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ResearchDetail | null>(null)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!token || !question.trim() || loading) return
    setLoading(true)
    setError(null)
    try {
      const data = await createResearch(token, question.trim())
      setResult(data)
      if (data.status === 'FAILED') {
        setError(data.error_message || data.verification?.error_message || 'Research failed.')
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : 'Research failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  const v = result?.verification
  const verificationFailed = v?.status === 'FAILED'
  const hasClaims = (v?.claim_verifications.length ?? 0) > 0

  return (
    <section className="rounded-[24px] border border-ink/10 bg-surface/75 p-6 shadow-[0_24px_60px_-52px_rgba(18,37,28,0.45)] sm:p-7">
      <p className="eyebrow text-brand">Phase 6 · Research mode</p>
      <h2 className="mt-3 font-serif text-[2rem] font-medium tracking-[-0.02em] text-ink">Research a question</h2>
      <p className="mt-3 max-w-2xl text-[14px] leading-7 text-ink-muted">
        VERITRACE searches the web, drafts a cited answer from retrieved sources, then verifies each claim against evidence.
      </p>

      <form onSubmit={onSubmit} className="mt-6 space-y-4">
        <label className="block">
          <span className="text-[12px] font-bold uppercase tracking-[0.14em] text-ink-muted">Question</span>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={4}
            maxLength={1000}
            placeholder="e.g. What are the main causes of urban heat islands?"
            className="mt-2 w-full rounded-2xl border border-ink/10 bg-white/80 px-4 py-3 text-[14px] leading-7 text-ink outline-none transition focus:border-brand/40 focus:ring-2 focus:ring-brand/10"
          />
        </label>
        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2.5 text-[13px] font-bold text-[#f4f1e8] transition hover:bg-brand-deep disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Search className="h-4 w-4" aria-hidden="true" />}
            {loading ? 'Researching…' : 'Research and verify'}
          </button>
          {loading && <p className="text-[12px] text-ink-muted">Searching sources, drafting, and verifying claims…</p>}
        </div>
      </form>

      {error && <div className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">{error}</div>}

      {result && (
        <div className="mt-8 space-y-6">
          <div className="rounded-2xl border border-ink/10 bg-white/70 p-5">
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Research status</p>
              <span className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${result.status === 'FAILED' ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-ink/10 bg-surface text-ink'}`}>{result.status}</span>
              {v && (
                <>
                  <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Verification status</p>
                  <span className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${v.status === 'FAILED' ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-ink/10 bg-surface text-ink'}`}>{v.status}</span>
                </>
              )}
            </div>

            {verificationFailed && (
              <div className="mt-4 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">Verification failed</p>
                  <p className="mt-1">{v.error_message || 'The verification stage did not complete successfully.'}</p>
                  {v.error_code && <p className="mt-1 text-[12px] text-rose-700/80">Code: {v.error_code}</p>}
                </div>
              </div>
            )}

            {result.draft_answer && (
              <>
                <p className="mt-4 text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Generated draft</p>
                <p className="mt-2 whitespace-pre-wrap text-[14px] leading-7 text-ink">{result.draft_answer}</p>
              </>
            )}
          </div>

          {result.source_urls.length > 0 && (() => {
            const { cited, retrievedNotCited } = groupResearchSources(result.source_urls, result.draft_answer)
            return (
              <div className="rounded-2xl border border-ink/10 bg-white/70 p-5">
                <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Sources</p>
                <div className="mt-4 space-y-4">
                  <div>
                    <p className="text-[12px] font-semibold text-ink">Cited sources</p>
                    {cited.length === 0 ? (
                      <p className="mt-2 text-[13px] leading-6 text-ink-muted">No ingested sources were cited by draft markers.</p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {cited.map(({ index, url }) => (
                          <li key={`cited-${index}-${url}`} className="text-[13px]">
                            <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-brand-deep underline decoration-brand/30 underline-offset-2 hover:decoration-brand">
                              <span className="font-semibold">[{index}]</span>
                              <span className="break-all">{url}</span>
                              <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            </a>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  {retrievedNotCited.length > 0 && (
                    <div>
                      <p className="text-[12px] font-semibold text-ink">Retrieved sources (not cited)</p>
                      <p className="mt-1 text-[12px] leading-5 text-ink-muted">Retrieved and ingested, but not referenced by citation markers in the draft.</p>
                      <ul className="mt-2 space-y-2">
                        {retrievedNotCited.map(({ index, url }) => (
                          <li key={`retrieved-${index}-${url}`} className="text-[13px]">
                            <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-brand-deep underline decoration-brand/30 underline-offset-2 hover:decoration-brand">
                              <span className="font-semibold">[{index}]</span>
                              <span className="break-all">{url}</span>
                              <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            )
          })()}

          {v && (
            <div className="rounded-2xl border border-ink/10 bg-white/70 p-5">
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink-muted">Claim-by-claim verification</p>

              {!verificationFailed && (
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ['Supported', v.supported_count],
                    ['Contradicted', v.contradicted_count],
                    ['Unsupported', v.unsupported_count],
                    ['Insufficient', v.insufficient_count],
                  ].map(([label, value]) => (
                    <div key={String(label)} className="rounded-xl border border-ink/10 bg-surface/70 px-3 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">{label}</p>
                      <p className="mt-1 text-[1.35rem] font-semibold text-ink">{value}</p>
                    </div>
                  ))}
                </div>
              )}

              {!hasClaims && (
                <p className="mt-4 text-[13px] leading-6 text-ink-muted">
                  {verificationFailed
                    ? 'No claim verdicts were produced because verification failed.'
                    : 'No claims were extracted for verification.'}
                </p>
              )}

              {hasClaims && (
                <div className="mt-5 space-y-4">
                  {v.claim_verifications.map((cv) => (
                    <article key={cv.id} className="rounded-xl border border-ink/10 bg-surface/60 p-4">
                      <div className="flex flex-wrap items-start gap-3">
                        <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-bold ${verdictTone(cv.verdict)}`}>{cv.verdict.replace('_', ' ')}</span>
                        <p className="text-[12px] text-ink-muted" title="AI model's reported confidence. Not a calibrated probability or guarantee of correctness.">
                        Model-reported confidence: {(cv.confidence * 100).toFixed(0)}%
                        <span className="sr-only"> (AI model-reported; not a calibrated probability or guarantee of correctness)</span>
                      </p>
                      </div>
                      <p className="mt-3 text-[14px] font-medium leading-7 text-ink">{cv.claim_text}</p>
                      <p className="mt-2 text-[13px] leading-6 text-ink-muted">{cv.explanation}</p>
                      {cv.evidence_passages.length > 0 && (
                        <div className="mt-3 space-y-2">
                          {cv.evidence_passages.map((ep) => (
                            <div key={ep.id} className="rounded-lg border border-ink/8 bg-white/80 px-3 py-3">
                              <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-ink-muted">
                                {ep.stance} · Evidence from page
                              </p>
                              <p className="mt-1 text-[12px] text-ink-muted">
                                {ep.source_title || ep.source_url}
                              </p>
                              {ep.quote_text && <p className="mt-2 text-[12px] leading-6 text-ink">“{ep.quote_text}”</p>}
                              {ep.provenance?.type === 'quoted_source_mentioned' && ep.provenance.mentioned_source_name && (
                                <p className="mt-2 text-[11px] leading-5 text-ink-muted">
                                  Page attributes this statement to {ep.provenance.mentioned_source_name} (as stated on this page).
                                </p>
                              )}
                              <a href={ep.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[12px] text-brand-deep underline decoration-brand/30 underline-offset-2">
                                {ep.source_url} <ExternalLink className="h-3 w-3" aria-hidden="true" />
                              </a>
                            </div>
                          ))}
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
