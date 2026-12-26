import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { fetchLiveness, fetchReadiness } from '@/lib/api'

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return {
    ...actual,
    fetchLiveness: vi.fn(),
    fetchReadiness: vi.fn(),
  }
})

const mockedLiveness = vi.mocked(fetchLiveness)
const mockedReadiness = vi.mocked(fetchReadiness)

const onlineLiveness = {
  status: 'ok' as const,
  service: 'VERITRACE API',
  version: '0.1.0',
  environment: 'test',
}

function renderApp(initialPath = '/') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('VERITRACE foundation workspace', () => {
  beforeEach(() => {
    mockedLiveness.mockReset()
    mockedReadiness.mockReset()
  })

  it('renders the workspace and reports an operational stack', async () => {
    mockedLiveness.mockResolvedValue(onlineLiveness)
    mockedReadiness.mockResolvedValue({
      status: 'ready',
      service: 'VERITRACE API',
      checks: { database: 'ok' },
    })

    renderApp()

    expect(
      screen.getByRole('heading', {
        name: /don't just trust the answer\. trace the evidence\./i,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Verify an existing answer')).toBeInTheDocument()
    expect(screen.getByText('Research a new question')).toBeInTheDocument()
    expect(screen.getByText('Insufficient evidence')).toBeInTheDocument()

    expect(await screen.findByText('All systems operational')).toBeInTheDocument()
    expect(screen.getByText('Connected')).toBeInTheDocument()
    expect(screen.getByText('Systems operational')).toBeInTheDocument()
    expect(screen.getByText('v0.1.0 · test')).toBeInTheDocument()
  })

  it('shows a clear offline state when the API cannot be reached', async () => {
    mockedLiveness.mockRejectedValue(new Error('connect ECONNREFUSED'))

    renderApp()

    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
    expect(screen.getByText('API offline')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /retry connection/i })).toBeInTheDocument()
    expect(screen.getByText('Unreachable')).toBeInTheDocument()
  })

  it('keeps the API online while flagging PostgreSQL as unavailable', async () => {
    mockedLiveness.mockResolvedValue(onlineLiveness)
    mockedReadiness.mockResolvedValue({
      status: 'not_ready',
      service: 'VERITRACE API',
      checks: { database: 'unavailable' },
    })

    renderApp()

    expect(await screen.findByText('API is online. Database is not ready.')).toBeInTheDocument()
    expect(screen.getAllByText('Database unavailable').length).toBeGreaterThan(0)
    expect(screen.getByText('Online')).toBeInTheDocument()
    expect(screen.getByText('Unavailable')).toBeInTheDocument()
  })

  it('retries the connection check from the status panel', async () => {
    const user = userEvent.setup()
    mockedLiveness.mockRejectedValueOnce(new Error('connect ECONNREFUSED'))
    mockedReadiness.mockResolvedValue({
      status: 'ready',
      service: 'VERITRACE API',
      checks: { database: 'ok' },
    })

    renderApp()

    const retryButton = await screen.findByRole('button', { name: /retry connection/i })
    mockedLiveness.mockResolvedValueOnce(onlineLiveness)
    await user.click(retryButton)

    expect(await screen.findByText('All systems operational')).toBeInTheDocument()
    expect(mockedLiveness).toHaveBeenCalledTimes(2)
  })

  it('opens and closes the mobile navigation drawer', async () => {
    const user = userEvent.setup()
    mockedLiveness.mockRejectedValue(new Error('connect ECONNREFUSED'))

    renderApp()

    await user.click(screen.getByRole('button', { name: /open navigation/i }))
    expect(screen.getByRole('dialog', { name: /workspace navigation/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /close navigation/i }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('shows a not-found page with a way back', () => {
    renderApp('/missing')

    expect(
      screen.getByRole('heading', { name: /this page hasn.t been charted yet/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to overview/i })).toBeInTheDocument()
  })
})
