import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import {
  ApiRequestError,
  fetchCurrentUser,
  fetchLiveness,
  fetchReadiness,
  fetchSource,
  fetchVerification,
  listAnswers,
  listSources,
  listVerifications,
  submitSource,
  submitVerification,
} from '@/lib/api'
import type { AuthUser } from '@/types/auth'
import type { VerificationDetail } from '@/types/verification'

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return {
    ...actual,
    fetchLiveness: vi.fn(),
    fetchReadiness: vi.fn(),
    fetchCurrentUser: vi.fn(),
    listSources: vi.fn(),
    submitSource: vi.fn(),
    fetchSource: vi.fn(),
    listAnswers: vi.fn(),
    submitAnswer: vi.fn(),
    fetchAnswer: vi.fn(),
    listVerifications: vi.fn(),
    submitVerification: vi.fn(),
    fetchVerification: vi.fn(),
  }
})

const mockedLiveness = vi.mocked(fetchLiveness)
const mockedReadiness = vi.mocked(fetchReadiness)
const mockedCurrentUser = vi.mocked(fetchCurrentUser)
const mockedListSources = vi.mocked(listSources)
const mockedSubmitSource = vi.mocked(submitSource)
const mockedFetchSource = vi.mocked(fetchSource)
const mockedListAnswers = vi.mocked(listAnswers)
const mockedListVerifications = vi.mocked(listVerifications)
const mockedSubmitVerification = vi.mocked(submitVerification)
const mockedFetchVerification = vi.mocked(fetchVerification)

const TOKEN_KEY = 'veritrace.auth.token'
const TOKEN = 'verify-workspace-token'

const alice: AuthUser = {
  id: '4f0f5c68-1a44-4b59-9d79-d29f9e4fe4c8',
  email: 'alice@example.com',
  is_guest: false,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
}

const detail: VerificationDetail = {
  id: 'v1111111-1111-4111-8111-111111111111',
  answer_id: 'a1111111-1111-4111-8111-111111111111',
  status: 'COMPLETED',
  claim_count: 2,
  supported_count: 1,
  contradicted_count: 0,
  unsupported_count: 0,
  insufficient_count: 1,
  error_code: null,
  error_message: null,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:05Z',
  completed_at: '2026-12-26T10:00:05Z',
  answer_preview: 'Apple was founded in 1976.',
  original_text: 'Apple was founded in 1976 [1]. Apple acquired Mars [1].',
  claim_verifications: [
    {
      id: 'cv1',
      claim_id: 'c1',
      claim_index: 0,
      claim_text: 'Apple was founded in 1976.',
      verdict: 'SUPPORTED',
      confidence: 0.9,
      explanation: 'The cited source states the founding year.',
      citation_summary: { citation_urls: ['https://example.com/apple'], has_citations: true },
      evidence_passages: [
        {
          id: 'e1',
          source_id: 's1',
          evidence_index: 0,
          source_url: 'https://example.com/apple',
          source_title: 'Apple',
          passage_text: 'Apple was founded in 1976.',
          quote_text: 'Apple was founded in 1976.',
          char_start: 0,
          char_end: 25,
          page_start: null,
          page_end: null,
          stance: 'SUPPORTS',
          quote_verified: true,
        },
      ],
    },
    {
      id: 'cv2',
      claim_id: 'c2',
      claim_index: 1,
      claim_text: 'Apple acquired Mars.',
      verdict: 'INSUFFICIENT_EVIDENCE',
      confidence: 0.6,
      explanation: 'The cited source does not mention Mars.',
      citation_summary: { citation_urls: ['https://example.com/apple'], has_citations: true },
      evidence_passages: [],
    },
  ],
}

function renderWorkspace() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/workspace']}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('VerificationWorkspace', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.sessionStorage.setItem(TOKEN_KEY, TOKEN)
    mockedLiveness.mockResolvedValue({ status: 'ok', service: 'veritrace-api', version: '0.1.0', environment: 'test' })
    mockedReadiness.mockResolvedValue({ status: 'ready', service: 'veritrace-api', checks: { database: 'ok' } })
    mockedCurrentUser.mockResolvedValue(alice)
    mockedListSources.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 })
    mockedListAnswers.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 })
    mockedListVerifications.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    mockedFetchVerification.mockResolvedValue(detail)
    mockedSubmitSource.mockRejectedValue(new ApiRequestError('not used'))
    mockedFetchSource.mockRejectedValue(new ApiRequestError('not used'))
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('submits an answer for verification and renders verdicts with evidence', async () => {
    const user = userEvent.setup()
    mockedSubmitVerification.mockResolvedValue(detail)
    renderWorkspace()

    expect(await screen.findByRole('heading', { name: /check whether the link actually backs the claim/i })).toBeInTheDocument()
    await user.type(screen.getByLabelText(/ai answer to verify/i), 'Apple was founded in 1976. Apple acquired Mars.')
    await user.type(screen.getByLabelText(/citation urls/i), 'https://example.com/apple')
    await user.click(screen.getByRole('button', { name: /verify citations/i }))

    await waitFor(() => {
      expect(mockedSubmitVerification).toHaveBeenCalledWith(TOKEN, 'Apple was founded in 1976. Apple acquired Mars.', ['https://example.com/apple'])
    })

    expect(await screen.findByText('Apple was founded in 1976.')).toBeInTheDocument()
    expect(screen.getAllByText('Supported').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Insufficient evidence').length).toBeGreaterThan(0)
    expect(screen.getByText(/The cited source states the founding year/i)).toBeInTheDocument()

    const buttons = screen.getAllByRole('button', { name: /inspect evidence/i })
    await user.click(buttons[0]!)
    expect(await screen.findByText(/quote verified/i)).toBeInTheDocument()
    expect(screen.getAllByText(/Apple was founded in 1976\./).length).toBeGreaterThan(0)
  })

  it('shows a safe error when verification fails', async () => {
    const user = userEvent.setup()
    mockedSubmitVerification.mockRejectedValue(new ApiRequestError('The AI verification provider is not configured on the server.'))
    renderWorkspace()

    await screen.findByRole('heading', { name: /check whether the link actually backs the claim/i })
    await user.type(screen.getByLabelText(/ai answer to verify/i), 'Test answer')
    await user.click(screen.getByRole('button', { name: /verify citations/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent('not configured')
  })
})
