import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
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
  listSources,
  submitSource,
} from '@/lib/api'
import type { AuthUser } from '@/types/auth'
import type {
  SourceDetail,
  SourceListResponse,
  SourceSummary,
  SubmitSourceResult,
} from '@/types/sources'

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
  }
})

const mockedLiveness = vi.mocked(fetchLiveness)
const mockedReadiness = vi.mocked(fetchReadiness)
const mockedCurrentUser = vi.mocked(fetchCurrentUser)
const mockedListSources = vi.mocked(listSources)
const mockedSubmitSource = vi.mocked(submitSource)
const mockedFetchSource = vi.mocked(fetchSource)

const TOKEN_KEY = 'veritrace.auth.token'
const TOKEN = 'source-workspace-token'

const alice: AuthUser = {
  id: '4f0f5c68-1a44-4b59-9d79-d29f9e4fe4c8',
  email: 'alice@example.com',
  is_guest: false,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
}

const EMPTY_LIST: SourceListResponse = { items: [], total: 0, limit: 50, offset: 0 }

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function makeSummary(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    original_url: 'https://example.com/report?utm_source=news',
    normalized_url: 'https://example.com/report',
    final_url: 'https://example.com/report',
    domain: 'example.com',
    status: 'EXTRACTED',
    content_type: 'text/html',
    title: 'Bridge Safety Report',
    author: 'Ada Lovelace',
    published_date: '2024-05-01T10:00:00Z',
    language: 'en',
    canonical_url: 'https://example.com/report',
    site_name: 'Example News',
    page_count: null,
    error_code: null,
    error_message: null,
    fetched_at: '2026-12-26T10:00:00Z',
    extracted_at: '2026-12-26T10:00:05Z',
    created_at: '2026-12-26T10:00:00Z',
    updated_at: '2026-12-26T10:00:05Z',
    ...overrides,
  }
}

function makeDetail(overrides: Partial<SourceDetail> = {}): SourceDetail {
  const text =
    'The north bridge passed its 2024 structural inspection with no critical defects.'
  return {
    ...makeSummary(),
    extracted_text: text,
    content_hash: 'a'.repeat(64),
    chunks: [
      {
        id: '22222222-2222-4222-8222-222222222222',
        chunk_index: 0,
        text,
        char_start: 0,
        char_end: text.length,
        page_start: null,
        page_end: null,
      },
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

describe('VERITRACE source ingestion workspace', () => {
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
    mockedSubmitSource.mockReset()
    mockedFetchSource.mockReset()
  })

  afterEach(() => {
    window.sessionStorage.clear()
  })

  it('shows a loading skeleton and an honest empty state before any source exists', async () => {
    const listDeferred = deferred<SourceListResponse>()
    mockedListSources.mockReturnValue(listDeferred.promise)

    renderWorkspace()

    expect(
      await screen.findByRole('heading', { name: /welcome back, alice/i }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Loading saved sources')).toBeInTheDocument()

    listDeferred.resolve(EMPTY_LIST)

    expect(await screen.findByText('No sources yet')).toBeInTheDocument()
    expect(
      screen.getByText('Your extracted sources will be readable here.'),
    ).toBeInTheDocument()
    expect(mockedListSources).toHaveBeenCalledWith(TOKEN, { limit: 50, offset: 0 }, expect.any(AbortSignal))
  })

  it('shows progress while ingesting, then previews extracted metadata, text, chunks, and history', async () => {
    const user = userEvent.setup()
    const detail = makeDetail()
    const submitDeferred = deferred<SubmitSourceResult>()
    mockedListSources
      .mockResolvedValueOnce(EMPTY_LIST)
      .mockResolvedValue({ items: [makeSummary()], total: 1, limit: 50, offset: 0 })
    mockedSubmitSource.mockReturnValue(submitDeferred.promise)

    renderWorkspace()

    expect(await screen.findByText('No sources yet')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Source URL'), 'https://example.com/report?utm_source=news')
    await user.click(screen.getByRole('button', { name: /ingest source/i }))

    expect(await screen.findByText('Ingesting source…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /ingesting/i })).toBeDisabled()
    expect(screen.getByText(/fetching safely, extracting readable text/i)).toBeInTheDocument()
    expect(mockedSubmitSource).toHaveBeenCalledWith(TOKEN, 'https://example.com/report?utm_source=news')

    submitDeferred.resolve({ source: detail, created: true })

    expect(await screen.findByText('Source extracted.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bridge Safety Report' })).toBeInTheDocument()
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByText('EN')).toBeInTheDocument()
    expect(screen.getByText('HTML page')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Extracted content preview' })).toBeInTheDocument()
    expect(
      screen.getAllByText(/north bridge passed its 2024 structural inspection/).length,
    ).toBeGreaterThan(0)
    expect(screen.getByText('Passage 1')).toBeInTheDocument()
    expect(screen.getByText(/chars 0–\d+/i)).toBeInTheDocument()
    expect(screen.getByLabelText('Source URL')).toHaveValue('')
    expect(await screen.findByRole('button', { name: /Bridge Safety Report/ })).toBeInTheDocument()
    expect(mockedFetchSource).not.toHaveBeenCalled()
  })

  it('reports a duplicate submission by reopening the saved extraction', async () => {
    const user = userEvent.setup()
    const detail = makeDetail()
    mockedListSources.mockResolvedValue({
      items: [makeSummary()],
      total: 1,
      limit: 50,
      offset: 0,
    })
    mockedFetchSource.mockResolvedValue(detail)
    mockedSubmitSource.mockResolvedValue({ source: detail, created: false })

    renderWorkspace()

    expect(await screen.findByRole('heading', { name: 'Bridge Safety Report' })).toBeInTheDocument()
    await user.type(screen.getByLabelText('Source URL'), 'https://example.com/report?utm_source=dup')
    await user.click(screen.getByRole('button', { name: /ingest source/i }))

    expect(await screen.findByText('Already in your workspace.')).toBeInTheDocument()
    expect(screen.getByText(/reopened the saved extraction/i)).toBeInTheDocument()
    expect(screen.queryByText('Source extracted.')).not.toBeInTheDocument()
  })

  it('never reports success when ingestion returns a blocked or failed status', async () => {
    const user = userEvent.setup()
    mockedListSources.mockResolvedValue(EMPTY_LIST)
    mockedSubmitSource.mockResolvedValue({
      source: makeDetail({
        id: '33333333-3333-4333-8333-333333333333',
        original_url: 'https://internal.example/admin',
        normalized_url: 'https://internal.example/admin',
        final_url: null,
        domain: 'internal.example',
        status: 'BLOCKED',
        title: null,
        author: null,
        language: null,
        canonical_url: null,
        site_name: null,
        content_type: null,
        fetched_at: null,
        extracted_at: null,
        extracted_text: null,
        content_hash: null,
        chunks: [],
        error_code: 'security_rejected',
        error_message: 'Private, local, and reserved IP addresses cannot be fetched.',
      }),
      created: true,
    })

    renderWorkspace()

    expect(await screen.findByText('No sources yet')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Source URL'), 'https://internal.example/admin')
    await user.click(screen.getByRole('button', { name: /ingest source/i }))

    expect(await screen.findByText('Source could not be read.')).toBeInTheDocument()
    expect(
      screen.getAllByText('Private, local, and reserved IP addresses cannot be fetched.').length,
    ).toBeGreaterThan(0)
    expect(screen.getByText('Blocked')).toBeInTheDocument()
    expect(screen.getByText('No readable text saved')).toBeInTheDocument()
    expect(screen.queryByText('Source extracted.')).not.toBeInTheDocument()
  })

  it('validates URLs locally and shows server validation errors safely', async () => {
    const user = userEvent.setup()
    mockedListSources.mockResolvedValue(EMPTY_LIST)
    mockedSubmitSource.mockRejectedValue(
      new ApiRequestError('Request validation failed.', {
        status: 422,
        code: 'validation_error',
        details: [
          {
            field: 'body.url',
            message: 'Value error, Server rejected this URL format.',
            type: 'value_error',
          },
        ],
      }),
    )

    renderWorkspace()

    expect(await screen.findByText('No sources yet')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /ingest source/i }))
    expect(screen.getByText('Enter a URL to ingest.')).toBeInTheDocument()
    expect(mockedSubmitSource).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('Source URL'), 'ftp://example.com/file')
    await user.click(screen.getByRole('button', { name: /ingest source/i }))
    expect(screen.getByText('Only http:// and https:// URLs are supported.')).toBeInTheDocument()
    expect(mockedSubmitSource).not.toHaveBeenCalled()

    await user.clear(screen.getByLabelText('Source URL'))
    await user.type(screen.getByLabelText('Source URL'), 'https://example.com/still-checked')
    await user.click(screen.getByRole('button', { name: /ingest source/i }))

    expect(await screen.findByText('Server rejected this URL format.')).toBeInTheDocument()
    expect(screen.queryByText('Request validation failed.')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Source URL')).toHaveValue('https://example.com/still-checked')
    expect(screen.getByLabelText('Source URL')).toHaveAttribute('aria-invalid', 'true')
  })

  it('shows a recoverable error state when the source library cannot load', async () => {
    const user = userEvent.setup()
    mockedListSources
      .mockRejectedValueOnce(
        new ApiRequestError('The server had a problem.', {
          status: 500,
          code: 'internal_error',
        }),
      )
      .mockResolvedValueOnce(EMPTY_LIST)

    renderWorkspace()

    expect(await screen.findByText('Could not load your sources')).toBeInTheDocument()
    expect(screen.getByText('The server had a problem.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /reload sources/i }))

    expect(await screen.findByText('No sources yet')).toBeInTheDocument()
    expect(mockedListSources).toHaveBeenCalledTimes(2)
  })

  it('switches between previous sources and shows PDF page references', async () => {
    const user = userEvent.setup()
    const older = makeSummary({
      id: '44444444-4444-4444-8444-444444444444',
      title: 'First Report',
      domain: 'first.example',
      normalized_url: 'https://first.example/report',
    })
    const newer = makeSummary({
      id: '55555555-5555-4555-8555-555555555555',
      title: 'Dam Inspection',
      domain: 'dam.example',
      normalized_url: 'https://dam.example/report.pdf',
      content_type: 'application/pdf',
      page_count: 2,
    })
    const firstDetail = makeDetail({ ...older })
    const pdfDetail = makeDetail({
      ...newer,
      author: 'Grace Hopper',
      content_type: 'application/pdf',
      page_count: 2,
      language: null,
      chunks: [
        {
          id: '66666666-6666-4666-8666-666666666666',
          chunk_index: 0,
          text: 'The first page states the dam holds 120 million litres.',
          char_start: 0,
          char_end: 60,
          page_start: 1,
          page_end: 2,
        },
      ],
    })

    mockedListSources.mockResolvedValue({
      items: [older, newer],
      total: 2,
      limit: 50,
      offset: 0,
    })
    mockedFetchSource.mockImplementation(async (_token, sourceId) =>
      sourceId === older.id ? firstDetail : pdfDetail,
    )

    renderWorkspace()

    expect(await screen.findByRole('heading', { name: 'First Report' })).toBeInTheDocument()
    const newerButton = screen.getByRole('button', { name: /Dam Inspection/ })
    expect(newerButton).toHaveAttribute('aria-pressed', 'false')

    await user.click(newerButton)

    expect(await screen.findByRole('heading', { name: 'Dam Inspection' })).toBeInTheDocument()
    expect(screen.getByText('Pages 1–2')).toBeInTheDocument()
    expect(screen.getByText('PDF document')).toBeInTheDocument()
    expect(screen.getByText('Grace Hopper')).toBeInTheDocument()
    expect(mockedFetchSource).toHaveBeenCalledWith(TOKEN, newer.id)
    expect(newerButton).toHaveAttribute('aria-pressed', 'true')
  })
})
