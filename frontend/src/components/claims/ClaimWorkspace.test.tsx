import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import {
  ApiRequestError,
  fetchAnswer,
  fetchCurrentUser,
  fetchLiveness,
  fetchReadiness,
  fetchSource,
  listAnswers,
  listSources,
  submitAnswer,
  submitSource,
} from '@/lib/api'
import type { AuthUser } from '@/types/auth'
import type {
  AnswerDetail,
  AnswerListResponse,
  AnswerSummary,
  Claim,
  ClaimCitation,
} from '@/types/claims'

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
  }
})

const mockedLiveness = vi.mocked(fetchLiveness)
const mockedReadiness = vi.mocked(fetchReadiness)
const mockedCurrentUser = vi.mocked(fetchCurrentUser)
const mockedListSources = vi.mocked(listSources)
const mockedSubmitSource = vi.mocked(submitSource)
const mockedFetchSource = vi.mocked(fetchSource)
const mockedListAnswers = vi.mocked(listAnswers)
const mockedSubmitAnswer = vi.mocked(submitAnswer)
const mockedFetchAnswer = vi.mocked(fetchAnswer)

const TOKEN_KEY = 'veritrace.auth.token'
const TOKEN = 'claim-workspace-token'
const EMPTY_LIST: AnswerListResponse = { items: [], total: 0, limit: 50, offset: 0 }

const alice: AuthUser = {
  id: '4f0f5c68-1a44-4b59-9d79-d29f9e4fe4c8',
  email: 'alice@example.com',
  is_guest: false,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function makeSummary(overrides: Partial<AnswerSummary> = {}): AnswerSummary {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    text_preview: 'Apple was founded in 1976. It is headquartered in Cupertino.',
    status: 'EXTRACTED',
    claim_count: 3,
    provider: 'gemini',
    model: 'gemini-2.5-flash',
    error_code: null,
    error_message: null,
    extracted_at: '2026-12-26T10:00:05Z',
    created_at: '2026-12-26T10:00:00Z',
    updated_at: '2026-12-26T10:00:05Z',
    ...overrides,
  }
}

function makeCitation(overrides: Partial<ClaimCitation> = {}): ClaimCitation {
  return {
    id: 'a1111111-1111-4111-8111-111111111111',
    citation_index: 0,
    marker: '[1]',
    marker_type: 'bracketed',
    reference_key: '1',
    source_url: 'https://example.com/founding',
    source_id: null,
    association_status: 'EXPLICIT',
    ambiguity_reason: null,
    ...overrides,
  }
}

function makeClaim(overrides: Partial<Claim> = {}): Claim {
  return {
    id: 'c1111111-1111-4111-8111-111111111111',
    claim_index: 0,
    text: 'Apple was founded in 1976.',
    sentence_index: 1,
    char_start: 7,
    char_end: 36,
    citation_status: 'EXPLICIT',
    citations: [makeCitation()],
    ...overrides,
  }
}

function makeDetail(overrides: Partial<AnswerDetail> = {}): AnswerDetail {
  const originalText = 'Hello! Apple was founded in 1976 [1]. It is headquartered in Cupertino [2].'
  return {
    ...makeSummary(),
    original_text: originalText,
    non_verifiable_statements: [
      {
        text: 'Hello!',
        sentence_index: 0,
        char_start: 0,
        char_end: 6,
        reason: 'greeting',
      },
    ],
    claims: [
      makeClaim(),
      makeClaim({
        id: 'c2222222-2222-4222-8222-222222222222',
        claim_index: 1,
        text: 'It is headquartered in Cupertino.',
        sentence_index: 2,
        char_start: 37,
        char_end: 81,
        citation_status: 'AMBIGUOUS',
        citations: [
          makeCitation({
            id: 'a2222222-2222-4222-8222-222222222222',
            marker: '[2]',
            reference_key: '2',
            source_url: 'https://example.com/hq',
            association_status: 'AMBIGUOUS',
            ambiguity_reason:
              'Citation marker appears inside the sentence; its exact attachment is ambiguous.',
          }),
        ],
      }),
      makeClaim({
        id: 'c3333333-3333-4333-8333-333333333333',
        claim_index: 2,
        text: 'The company reported $391 billion in revenue.',
        sentence_index: 3,
        char_start: 82,
        char_end: 128,
        citation_status: 'NONE',
        citations: [],
      }),
    ],
    ...overrides,
  }
}

function renderWorkspace() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 300_000, staleTime: 30_000 },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/workspace']}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('VERITRACE atomic claim extraction workspace', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.sessionStorage.setItem(TOKEN_KEY, TOKEN)
    mockedLiveness.mockResolvedValue({
      status: 'ok',
      service: 'VERITRACE API',
      version: '0.1.0',
      environment: 'test',
    })
    mockedReadiness.mockResolvedValue({
      status: 'ready',
      service: 'VERITRACE API',
      checks: { database: 'ok' },
    })
    mockedCurrentUser.mockResolvedValue(alice)
    mockedListSources.mockReset()
    mockedListSources.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 })
    mockedSubmitSource.mockReset()
    mockedFetchSource.mockReset()
    mockedListAnswers.mockReset()
    mockedListAnswers.mockResolvedValue(EMPTY_LIST)
    mockedSubmitAnswer.mockReset()
    mockedFetchAnswer.mockReset()
  })

  afterEach(() => {
    window.sessionStorage.clear()
  })

  it('shows a loading skeleton and an honest empty state before any answer is extracted', async () => {
    const listDeferred = deferred<AnswerListResponse>()
    mockedListAnswers.mockReturnValue(listDeferred.promise)

    renderWorkspace()

    expect(
      await screen.findByRole('heading', { name: /welcome back, alice/i }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Loading saved extractions')).toBeInTheDocument()

    listDeferred.resolve(EMPTY_LIST)

    expect(await screen.findByText('No answers extracted yet')).toBeInTheDocument()
    expect(
      screen.getByText('Your extracted claims will be readable here.'),
    ).toBeInTheDocument()
    expect(mockedListAnswers).toHaveBeenCalledWith(
      TOKEN,
      { limit: 50, offset: 0 },
      expect.any(AbortSignal),
    )
  })

  it('shows progress while extracting, then renders original answer, claims, citations, and flags', async () => {
    const user = userEvent.setup()
    const detail = makeDetail()
    const submitDeferred = deferred<AnswerDetail>()
    mockedListAnswers
      .mockResolvedValueOnce(EMPTY_LIST)
      .mockResolvedValue({
        items: [makeSummary()],
        total: 1,
        limit: 50,
        offset: 0,
      })
    mockedSubmitAnswer.mockReturnValue(submitDeferred.promise)

    renderWorkspace()
    expect(await screen.findByText('No answers extracted yet')).toBeInTheDocument()

    const answerText = detail.original_text
    const textarea = screen.getByLabelText('AI-generated answer')
    await user.click(textarea)
    await user.paste(answerText)
    await user.click(screen.getByRole('button', { name: /extract claims/i }))

    expect(await screen.findByText('Extracting atomic claims…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /extracting/i })).toBeDisabled()
    expect(textarea).toBeDisabled()
    expect(screen.getByText(/splitting compound sentences/i)).toBeInTheDocument()
    expect(mockedSubmitAnswer).toHaveBeenCalledWith(TOKEN, answerText)

    submitDeferred.resolve(detail)

    expect(await screen.findByText('Claims extracted.')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: '3 atomic claims extracted' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Preserved exactly as submitted' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Original answer')).toBeInTheDocument()
    expect(screen.getByText(answerText)).toBeInTheDocument()

    expect(screen.getByText('Claim 1')).toBeInTheDocument()
    expect(screen.getByText('Claim 2')).toBeInTheDocument()
    expect(screen.getByText('Claim 3')).toBeInTheDocument()
    expect(screen.getByText('Apple was founded in 1976.')).toBeInTheDocument()
    expect(screen.getByText('It is headquartered in Cupertino.')).toBeInTheDocument()
    expect(screen.getByText('The company reported $391 billion in revenue.')).toBeInTheDocument()

    expect(screen.getByText('Cited')).toBeInTheDocument()
    expect(screen.getAllByText('Ambiguous citation').length).toBeGreaterThan(0)
    expect(screen.getByText('Uncited')).toBeInTheDocument()
    expect(screen.getByText('Ambiguous association')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Citation marker appears inside the sentence; its exact attachment is ambiguous.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Uncited: the original sentence did not contain a citation marker or URL.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /example\.com\/founding/i })).toHaveAttribute(
      'href',
      'https://example.com/founding',
    )
    expect(screen.getByRole('link', { name: /example\.com\/hq/i })).toHaveAttribute(
      'href',
      'https://example.com/hq',
    )

    expect(screen.getByRole('heading', { name: 'Non-verifiable statements' })).toBeInTheDocument()
    expect(screen.getByText('Hello!')).toBeInTheDocument()
    expect(screen.getByText('greeting')).toBeInTheDocument()

    expect(textarea).toHaveValue('')
    expect(await screen.findByRole('button', { name: /Apple was founded in 1976/i })).toBeInTheDocument()
    expect(mockedFetchAnswer).not.toHaveBeenCalled()
  })

  it('shows an explicit failed state when extraction does not complete', async () => {
    const user = userEvent.setup()
    const failedAnswer = makeDetail({
      status: 'FAILED',
      claim_count: 0,
      claims: [],
      non_verifiable_statements: [],
      error_code: 'provider_timeout',
      error_message: 'The AI provider took too long to respond. Please try again.',
      extracted_at: null,
      text_preview: 'Bridge report answer.',
      original_text: 'Bridge report answer.',
    })
    mockedListAnswers.mockResolvedValue(EMPTY_LIST)
    mockedSubmitAnswer.mockResolvedValue(failedAnswer)

    renderWorkspace()
    expect(await screen.findByText('No answers extracted yet')).toBeInTheDocument()

    await user.type(screen.getByLabelText('AI-generated answer'), 'Bridge report answer.')
    await user.click(screen.getByRole('button', { name: /extract claims/i }))

    expect(await screen.findByText('Claim extraction failed.')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Extraction did not complete' }),
    ).toBeInTheDocument()
    expect(screen.getByText('No claims were saved for this answer.')).toBeInTheDocument()
    expect(screen.getAllByText(failedAnswer.error_message ?? '').length).toBeGreaterThan(0)
    expect(screen.getByText('Failure code: provider_timeout')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Preserved exactly as submitted' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Ordered factual claims' })).not.toBeInTheDocument()
    expect(screen.queryByText('Claims extracted.')).not.toBeInTheDocument()
  })

  it('validates empty answers locally and reports server validation errors safely', async () => {
    const user = userEvent.setup()
    mockedListAnswers.mockResolvedValue(EMPTY_LIST)
    mockedSubmitAnswer.mockRejectedValue(
      new ApiRequestError('Request validation failed.', {
        status: 422,
        code: 'validation_error',
        details: [
          {
            field: 'body.text',
            message: 'Value error, Answer must be at most 20,000 characters.',
            type: 'value_error',
          },
        ],
      }),
    )

    renderWorkspace()
    expect(await screen.findByText('No answers extracted yet')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /extract claims/i }))
    expect(screen.getByText('Paste an answer to extract claims from.')).toBeInTheDocument()
    expect(mockedSubmitAnswer).not.toHaveBeenCalled()

    const textarea = screen.getByLabelText('AI-generated answer')
    await user.type(textarea, 'A long answer the server rejects.')
    await user.click(screen.getByRole('button', { name: /extract claims/i }))

    expect(await screen.findByText('Answer could not be submitted')).toBeInTheDocument()
    expect(
      screen.getByText('Answer must be at most 20,000 characters.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Request validation failed.')).not.toBeInTheDocument()
    expect(textarea).toHaveValue('A long answer the server rejects.')
    expect(textarea).toHaveAttribute('aria-invalid', 'true')
  })

  it('switches between previous extractions and loads claim detail on demand', async () => {
    const user = userEvent.setup()
    const newer = makeSummary({
      id: '11111111-1111-4111-8111-111111111111',
      text_preview: 'Newer answer about Apple.',
      claim_count: 1,
    })
    const older = makeSummary({
      id: '22222222-2222-4222-8222-222222222222',
      text_preview: 'Older answer about bridges.',
      claim_count: 2,
    })
    const newerDetail = makeDetail({
      ...newer,
      original_text: 'Newer answer about Apple. Full original text.',
      claims: [makeClaim({ text: 'Apple was founded in 1976.' })],
      claim_count: 1,
    })
    const olderDetail = makeDetail({
      ...older,
      original_text: 'Older answer about bridges. Full original text.',
      claims: [
        makeClaim({
          id: 'c4444444-4444-4444-8444-444444444444',
          text: 'The bridge opened in 1998.',
          sentence_index: 0,
          char_start: 0,
          char_end: 26,
          citations: [],
          citation_status: 'NONE',
        }),
      ],
      non_verifiable_statements: [],
      claim_count: 1,
    })
    const olderDeferred = deferred<AnswerDetail>()
    mockedListAnswers.mockResolvedValue({
      items: [newer, older],
      total: 2,
      limit: 50,
      offset: 0,
    })
    mockedFetchAnswer.mockImplementation(async (_token, answerId) => {
      if (answerId === newer.id) return newerDetail
      return olderDeferred.promise
    })

    renderWorkspace()

    expect(await screen.findByText('Newer answer about Apple.')).toBeInTheDocument()
    expect(await screen.findByText('Apple was founded in 1976.')).toBeInTheDocument()
    expect(screen.getByText('Newer answer about Apple. Full original text.')).toBeInTheDocument()
    expect(mockedFetchAnswer).toHaveBeenCalledWith(TOKEN, newer.id)

    const olderButton = screen.getByRole('button', { name: /Older answer about bridges/i })
    expect(olderButton).toHaveAttribute('aria-pressed', 'false')
    await user.click(olderButton)

    expect(await screen.findByText('Loading extraction details')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Older answer about bridges/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(mockedFetchAnswer).toHaveBeenCalledWith(TOKEN, older.id)

    olderDeferred.resolve(olderDetail)

    expect(await screen.findByText('The bridge opened in 1998.')).toBeInTheDocument()
    expect(screen.getByText('Uncited')).toBeInTheDocument()
    expect(screen.queryByText('Non-verifiable statements')).not.toBeInTheDocument()
  })

  it('shows a recoverable error when the extraction history cannot load', async () => {
    const user = userEvent.setup()
    mockedListAnswers
      .mockRejectedValueOnce(
        new ApiRequestError('The server had a problem.', {
          status: 500,
          code: 'internal_error',
        }),
      )
      .mockResolvedValueOnce(EMPTY_LIST)

    renderWorkspace()

    expect(await screen.findByText('Could not load your extractions')).toBeInTheDocument()
    expect(screen.getByText('The server had a problem.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /reload extractions/i }))

    expect(await screen.findByText('No answers extracted yet')).toBeInTheDocument()
    expect(mockedListAnswers).toHaveBeenCalledTimes(2)
    await waitFor(() => {
      expect(screen.queryByText('Could not load your extractions')).not.toBeInTheDocument()
    })
  })
})
