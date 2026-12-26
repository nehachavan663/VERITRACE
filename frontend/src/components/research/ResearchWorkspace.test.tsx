import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import { ResearchWorkspace } from '@/components/research/ResearchWorkspace'
import { createResearch } from '@/lib/api'

vi.mock('@/auth/authContext', () => ({
  useAuth: () => ({ token: 't' }),
}))
vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return { ...actual, createResearch: vi.fn() }
})

const mockedCreate = vi.mocked(createResearch)

describe('ResearchWorkspace', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('submits a question and renders the research report', async () => {
    mockedCreate.mockResolvedValue({
      id: 'r1',
      question: 'What causes rain?',
      status: 'COMPLETED',
      draft_answer: 'Rain forms when moist air rises [1].',
      source_urls: ['https://example.com/rain'],
      verification_session_id: 'v1',
      error_code: null,
      error_message: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      search_results: [],
      verification: {
        id: 'v1', answer_id: 'a1', status: 'COMPLETED', claim_count: 1,
        supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: 'Rain forms...', original_text: 'Rain forms when moist air rises [1].',
        claim_verifications: [{
          id: 'cv1', claim_id: 'c1', claim_index: 0, claim_text: 'Rain forms when moist air rises.',
          verdict: 'SUPPORTED', confidence: 0.9, explanation: 'Supported by source.',
          citation_summary: {}, evidence_passages: [{
            id: 'e1', source_id: 's1', evidence_index: 0, source_url: 'https://example.com/rain',
            source_title: 'Rain', passage_text: 'Moist air rises and cools.', quote_text: 'Moist air rises',
            char_start: 0, char_end: 10, page_start: null, page_end: null, stance: 'SUPPORTS', quote_verified: true,
          }],
        }],
      },
    })

    render(<ResearchWorkspace />)
    await userEvent.type(screen.getByLabelText('Question'), 'What causes rain?')
    await userEvent.click(screen.getByRole('button', { name: /research and verify/i }))

    expect(await screen.findByText('Generated draft')).toBeInTheDocument()
    expect(screen.getByText('Rain forms when moist air rises [1].')).toBeInTheDocument()
    expect(screen.getByText('SUPPORTED')).toBeInTheDocument()
    expect(screen.getByText(/Model-reported confidence: 90%/)).toBeInTheDocument()
    expect(screen.getAllByText('https://example.com/rain').length).toBeGreaterThan(0)
    await waitFor(() => expect(mockedCreate).toHaveBeenCalledWith('t', 'What causes rain?'))
  })

  it('separates cited and uncited retrieved sources and preserves numbering', async () => {
    mockedCreate.mockResolvedValue({
      id: 'r4',
      question: 'What is the capital of France?',
      status: 'COMPLETED',
      draft_answer: 'Paris is the capital of France [1].',
      source_urls: ['https://example.com/cited', 'https://huggingface.co/datasets/example/viewer'],
      verification_session_id: 'v4',
      error_code: null,
      error_message: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      search_results: [],
      verification: {
        id: 'v4', answer_id: 'a4', status: 'COMPLETED', claim_count: 1,
        supported_count: 1, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: null, error_message: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: 'Paris...', original_text: 'Paris is the capital of France [1].',
        claim_verifications: [{
          id: 'cv4', claim_id: 'c4', claim_index: 0, claim_text: 'Paris is the capital of France.',
          verdict: 'SUPPORTED', confidence: 1, explanation: 'Supported.',
          citation_summary: {}, evidence_passages: [],
        }],
      },
    })

    render(<ResearchWorkspace />)
    await userEvent.type(screen.getByLabelText('Question'), 'Capital of France?')
    await userEvent.click(screen.getByRole('button', { name: /research and verify/i }))

    expect(await screen.findByText('Cited sources')).toBeInTheDocument()
    expect(screen.getByText('Retrieved sources (not cited)')).toBeInTheDocument()
    expect(screen.getByText('https://example.com/cited')).toBeInTheDocument()
    expect(screen.getByText('https://huggingface.co/datasets/example/viewer')).toBeInTheDocument()
    // original numbering preserved
    expect(screen.getByText('[1]')).toBeInTheDocument()
    expect(screen.getByText('[2]')).toBeInTheDocument()
  })

  it('shows an error when research fails', async () => {
    mockedCreate.mockResolvedValue({
      id: 'r2', question: 'q', status: 'FAILED', draft_answer: null, source_urls: [],
      verification_session_id: null, error_code: 'research_input_error', error_message: 'No web sources were found for this question.',
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      search_results: [], verification: null,
    })

    render(<ResearchWorkspace />)
    await userEvent.type(screen.getByLabelText('Question'), 'Unknown topic')
    await userEvent.click(screen.getByRole('button', { name: /research and verify/i }))
    expect(await screen.findByText('No web sources were found for this question.')).toBeInTheDocument()
  })

  it('shows verification failure and does not present it as successful verification', async () => {
    mockedCreate.mockResolvedValue({
      id: 'r3', question: 'q', status: 'FAILED', draft_answer: 'Draft [1].', source_urls: ['https://example.com'],
      verification_session_id: 'v3', error_code: 'provider_unavailable', error_message: 'The AI provider is temporarily unavailable. Please try again.',
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
      search_results: [], verification: {
        id: 'v3', answer_id: 'a3', status: 'FAILED', claim_count: 0,
        supported_count: 0, contradicted_count: 0, unsupported_count: 0, insufficient_count: 0,
        error_code: 'provider_unavailable', error_message: 'The AI provider is temporarily unavailable. Please try again.',
        created_at: new Date().toISOString(), updated_at: new Date().toISOString(), completed_at: new Date().toISOString(),
        answer_preview: null, original_text: 'Draft [1].', claim_verifications: [],
      },
    })

    render(<ResearchWorkspace />)
    await userEvent.type(screen.getByLabelText('Question'), 'What happened?')
    await userEvent.click(screen.getByRole('button', { name: /research and verify/i }))

    expect(await screen.findByText('Verification failed')).toBeInTheDocument()
    expect(screen.getAllByText(/temporarily unavailable/i).length).toBeGreaterThan(0)
    expect(screen.getByText(/Code: provider_unavailable/)).toBeInTheDocument()
    expect(screen.getByText(/No claim verdicts were produced because verification failed/i)).toBeInTheDocument()
  })
})
