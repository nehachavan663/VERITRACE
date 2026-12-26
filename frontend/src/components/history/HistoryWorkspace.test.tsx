import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import { HistoryWorkspace } from '@/components/history/HistoryWorkspace'
import { deleteVerification, fetchVerification, listResearch, listVerifications } from '@/lib/api'

vi.mock('@/auth/authContext', () => ({ useAuth: () => ({ token: 't' }) }))
vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return { ...actual, listVerifications: vi.fn(), listResearch: vi.fn(), fetchVerification: vi.fn(), fetchResearch: vi.fn(), deleteVerification: vi.fn(), deleteResearch: vi.fn() }
})

const mockedListV = vi.mocked(listVerifications)
const mockedListR = vi.mocked(listResearch)
const mockedFetchV = vi.mocked(fetchVerification)
const mockedDeleteV = vi.mocked(deleteVerification)

describe('HistoryWorkspace', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('loads history and opens a verification report', async () => {
    mockedListV.mockResolvedValue({ items: [{
      id: 'v1', answer_id: 'a1', status: 'COMPLETED', claim_count: 1,
      supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
      error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      answer_preview: 'Earth is round',
    }], total: 1, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedFetchV.mockResolvedValue({
      id: 'v1', answer_id: 'a1', status: 'COMPLETED', claim_count: 1,
      supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
      error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      answer_preview: 'Earth is round', original_text: 'Earth is round [1].',
      claim_verifications: [{ id:'cv1', claim_id:'c1', claim_index:0, claim_text:'Earth is round.', verdict:'SUPPORTED', confidence:0.9, explanation:'ok', citation_summary:{}, evidence_passages:[] }],
    })

    render(<HistoryWorkspace />)
    expect(await screen.findByText('Earth is round')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Open' }))
    expect(await screen.findByText('Verification report')).toBeInTheDocument()
    expect(screen.getByText('Earth is round [1].')).toBeInTheDocument()
  })

  it('deletes a verification session', async () => {
    mockedListV.mockResolvedValue({ items: [{
      id: 'v1', answer_id: 'a1', status: 'COMPLETED', claim_count: 1,
      supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
      error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      answer_preview: 'To delete',
    }], total: 1, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedDeleteV.mockResolvedValue(undefined)

    render(<HistoryWorkspace />)
    expect(await screen.findByText('To delete')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /delete/i }))
    await waitFor(() => expect(mockedDeleteV).toHaveBeenCalledWith('t', 'v1'))
    await waitFor(() => expect(screen.queryByText('To delete')).not.toBeInTheDocument())
  })

  it('shows empty state', async () => {
    mockedListV.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    render(<HistoryWorkspace />)
    expect(await screen.findByText('No verification sessions yet.')).toBeInTheDocument()
  })

  it('separates cited and uncited sources in research report and shows model-reported confidence', async () => {
    const { fetchResearch } = await import('@/lib/api')
    mockedListV.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [{
      id: 'r2', question: 'Capital?', status: 'COMPLETED', draft_answer: 'Paris [1].', source_urls: ['https://example.com/cited', 'https://example.com/uncited'],
      verification_session_id: 'v2', error_code: null, error_message: null,
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
    }], total: 1, limit: 20, offset: 0 })
    vi.mocked(fetchResearch).mockResolvedValue({
      id: 'r2', question: 'Capital?', status: 'COMPLETED', draft_answer: 'Paris [1].', source_urls: ['https://example.com/cited', 'https://example.com/uncited'],
      verification_session_id: 'v2', error_code: null, error_message: null,
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      search_results: [], verification: {
        id: 'v2', answer_id: 'a2', status: 'COMPLETED', claim_count: 1,
        supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: null, original_text: 'Paris [1].', claim_verifications: [{
          id:'cv2', claim_id:'c2', claim_index:0, claim_text:'Paris is capital.', verdict:'SUPPORTED', confidence:1, explanation:'ok', citation_summary:{}, evidence_passages:[]
        }],
      },
    })

    render(<HistoryWorkspace />)
    await userEvent.click(await screen.findByRole('button', { name: 'Research sessions' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    expect(await screen.findByText('Cited sources')).toBeInTheDocument()
    expect(screen.getByText('Retrieved sources (not cited)')).toBeInTheDocument()
    expect(screen.getByText('[1] https://example.com/cited')).toBeInTheDocument()
    expect(screen.getByText('[2] https://example.com/uncited')).toBeInTheDocument()
    expect(screen.getByText(/Model-reported confidence: 100%/)).toBeInTheDocument()
  })

  it('shows page evidence provenance and explicit attribution when present', async () => {
    const { fetchResearch } = await import('@/lib/api')
    mockedListV.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [{
      id: 'r3', question: 'Capital?', status: 'COMPLETED', draft_answer: 'Paris [1].', source_urls: ['https://example.com/page'],
      verification_session_id: 'v3', error_code: null, error_message: null,
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
    }], total: 1, limit: 20, offset: 0 })
    vi.mocked(fetchResearch).mockResolvedValue({
      id: 'r3', question: 'Capital?', status: 'COMPLETED', draft_answer: 'Paris [1].', source_urls: ['https://example.com/page'],
      verification_session_id: 'v3', error_code: null, error_message: null,
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      search_results: [], verification: {
        id: 'v3', answer_id: 'a3', status: 'COMPLETED', claim_count: 1,
        supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: null, original_text: 'Paris [1].', claim_verifications: [{
          id:'cv3', claim_id:'c3', claim_index:0, claim_text:'Paris is capital.', verdict:'SUPPORTED', confidence:0.9, explanation:'ok', citation_summary:{}, evidence_passages:[{
            id:'ep3', source_id:'s1', evidence_index:0, source_url:'https://example.com/page', source_title:'Example Page',
            passage_text:'Britannica describes Paris as capital.', quote_text:'Paris as capital', char_start:0, char_end:10, page_start:null, page_end:null,
            stance:'SUPPORTS', quote_verified:true, provenance:{ type:'quoted_source_mentioned', mentioned_source_name:'Britannica', note:'Page text attributes this statement to the named source.' }
          }]
        }],
      },
    })

    render(<HistoryWorkspace />)
    await userEvent.click(await screen.findByRole('button', { name: 'Research sessions' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    expect(await screen.findByText(/Evidence from page/i)).toBeInTheDocument()
    expect(screen.getByText(/Page attributes this statement to Britannica/i)).toBeInTheDocument()
  })

  it('shows verification failure for a research report', async () => {
    const { fetchResearch } = await import('@/lib/api')
    mockedListV.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedListR.mockResolvedValue({ items: [{
      id: 'r1', question: 'Q', status: 'FAILED', draft_answer: 'Draft', source_urls: ['https://example.com'],
      verification_session_id: 'v1', error_code: 'provider_unavailable', error_message: 'Provider unavailable',
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
    }], total: 1, limit: 20, offset: 0 })
    vi.mocked(fetchResearch).mockResolvedValue({
      id: 'r1', question: 'Q', status: 'FAILED', draft_answer: 'Draft', source_urls: ['https://example.com'],
      verification_session_id: 'v1', error_code: 'provider_unavailable', error_message: 'Provider unavailable',
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      search_results: [], verification: {
        id: 'v1', answer_id: 'a1', status: 'FAILED', claim_count: 0,
        supported_count: 0, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: 'provider_unavailable', error_message: 'The AI provider is temporarily unavailable. Please try again.',
        created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: null, original_text: 'Draft', claim_verifications: [],
      },
    })

    render(<HistoryWorkspace />)
    await userEvent.click(await screen.findByRole('button', { name: 'Research sessions' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    expect(await screen.findByText('Verification failed')).toBeInTheDocument()
    expect(screen.getByText(/Code: provider_unavailable/)).toBeInTheDocument()
    expect(screen.getByText(/No claim verdicts were produced because verification failed/i)).toBeInTheDocument()
  })
})
