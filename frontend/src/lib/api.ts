import axios from 'axios'

import type { ApiErrorDetail, AuthCredentials, AuthResponse, AuthUser } from '@/types/auth'
import type { AnswerDetail, AnswerListResponse } from '@/types/claims'
import type { LivenessResponse, ReadinessResponse } from '@/types/health'
import type {
  SourceDetail,
  SourceListResponse,
  SubmitSourceResult,
} from '@/types/sources'
import type {
  VerificationDetail,
  VerificationListResponse,
} from '@/types/verification'

const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1'

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() || DEFAULT_API_BASE_URL
).replace(/\/+$/, '')

export const API_DOCS_URL =
  import.meta.env.VITE_API_DOCS_URL?.trim() ||
  `${API_BASE_URL.replace(/\/api\/v1$/, '')}/docs`

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 8_000,
  headers: { Accept: 'application/json' },
})

export async function fetchLiveness(): Promise<LivenessResponse> {
  const { data } = await apiClient.get<LivenessResponse>('/health')
  return data
}

export async function fetchReadiness(): Promise<ReadinessResponse> {
  try {
    const { data } = await apiClient.get<ReadinessResponse>('/health/ready')
    return data
  } catch (error) {
    // A 503 is an expected readiness response, not a transport failure.
    if (axios.isAxiosError(error) && error.response) {
      const body = error.response.data as Partial<ReadinessResponse> | undefined
      if (body && body.status === 'not_ready' && body.checks?.database) {
        return body as ReadinessResponse
      }
    }
    throw error
  }
}

/** A normalized API failure that is safe to show in the interface. */
export class ApiRequestError extends Error {
  readonly status: number | null
  readonly code: string
  readonly details: ApiErrorDetail[]

  constructor(
    message: string,
    options: { status?: number | null; code?: string; details?: ApiErrorDetail[] } = {},
  ) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = options.status ?? null
    this.code = options.code ?? 'unknown_error'
    this.details = options.details ?? []
  }
}

interface ErrorEnvelope {
  error?: {
    code?: unknown
    message?: unknown
    details?: unknown
  }
}

function parseDetails(raw: unknown): ApiErrorDetail[] {
  if (!Array.isArray(raw)) return []
  return raw.flatMap((item): ApiErrorDetail[] => {
    if (
      typeof item === 'object' &&
      item !== null &&
      'field' in item &&
      'message' in item &&
      typeof item.field === 'string' &&
      typeof item.message === 'string'
    ) {
      const detail: ApiErrorDetail = { field: item.field, message: item.message }
      if ('type' in item && typeof item.type === 'string') detail.type = item.type
      return [detail]
    }
    return []
  })
}

export function normalizeApiError(error: unknown): ApiRequestError {
  if (error instanceof ApiRequestError) return error

  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return new ApiRequestError('We could not reach the VERITRACE API.', {
        code: 'network_error',
      })
    }

    const status = error.response.status
    const body = error.response.data as ErrorEnvelope | undefined
    const envelope = body?.error
    const message =
      typeof envelope?.message === 'string' && envelope.message.trim()
        ? envelope.message
        : `Request failed with status ${status}.`
    const code =
      typeof envelope?.code === 'string' && envelope.code.trim() ? envelope.code : 'http_error'
    return new ApiRequestError(message, {
      status,
      code,
      details: parseDetails(envelope?.details),
    })
  }

  return new ApiRequestError('An unexpected error occurred. Please try again.')
}

function bearerHeader(token: string): { Authorization: string } {
  return { Authorization: `Bearer ${token}` }
}

export async function registerAccount(input: AuthCredentials): Promise<AuthResponse> {
  try {
    const { data } = await apiClient.post<AuthResponse>('/auth/register', input)
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function loginAccount(input: AuthCredentials): Promise<AuthResponse> {
  try {
    const { data } = await apiClient.post<AuthResponse>('/auth/login', input)
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function createGuestSession(): Promise<AuthResponse> {
  try {
    const { data } = await apiClient.post<AuthResponse>('/auth/guest')
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function fetchCurrentUser(token: string): Promise<AuthUser> {
  try {
    const { data } = await apiClient.get<AuthUser>('/auth/me', {
      headers: bearerHeader(token),
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function logoutSession(token: string): Promise<void> {
  try {
    await apiClient.post('/auth/logout', undefined, {
      headers: bearerHeader(token),
    })
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function listSources(
  token: string,
  options: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<SourceListResponse> {
  try {
    const { data } = await apiClient.get<SourceListResponse>('/sources', {
      headers: bearerHeader(token),
      params: { limit: options.limit ?? 50, offset: options.offset ?? 0 },
      signal,
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function submitSource(token: string, url: string): Promise<SubmitSourceResult> {
  try {
    // Ingestion is synchronous and can include a fetch plus PDF/text extraction,
    // so this request intentionally gets a longer timeout than auth calls.
    const response = await apiClient.post<SourceDetail>(
      '/sources',
      { url },
      { headers: bearerHeader(token), timeout: 60_000 },
    )
    return { source: response.data, created: response.status === 201 }
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function fetchSource(token: string, sourceId: string): Promise<SourceDetail> {
  try {
    const { data } = await apiClient.get<SourceDetail>(`/sources/${sourceId}`, {
      headers: bearerHeader(token),
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}


export async function listAnswers(
  token: string,
  options: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<AnswerListResponse> {
  try {
    const { data } = await apiClient.get<AnswerListResponse>('/answers', {
      headers: bearerHeader(token),
      params: { limit: options.limit ?? 50, offset: options.offset ?? 0 },
      signal,
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function submitAnswer(token: string, text: string): Promise<AnswerDetail> {
  try {
    // Extraction makes one synchronous LLM call, so allow a longer client timeout
    // than ordinary CRUD requests while still bounding the wait.
    const { data } = await apiClient.post<AnswerDetail>(
      '/answers',
      { text },
      { headers: bearerHeader(token), timeout: 60_000 },
    )
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function fetchAnswer(token: string, answerId: string): Promise<AnswerDetail> {
  try {
    const { data } = await apiClient.get<AnswerDetail>(`/answers/${answerId}`, {
      headers: bearerHeader(token),
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function listVerifications(
  token: string,
  options: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<VerificationListResponse> {
  try {
    const { data } = await apiClient.get<VerificationListResponse>('/verifications', {
      headers: bearerHeader(token),
      params: { limit: options.limit ?? 50, offset: options.offset ?? 0 },
      signal,
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function submitVerification(
  token: string,
  text: string,
  citationUrls: string[],
): Promise<VerificationDetail> {
  try {
    const { data } = await apiClient.post<VerificationDetail>(
      '/verifications',
      { text, citation_urls: citationUrls },
      { headers: bearerHeader(token), timeout: 120_000 },
    )
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function fetchVerification(token: string, sessionId: string): Promise<VerificationDetail> {
  try {
    const { data } = await apiClient.get<VerificationDetail>(`/verifications/${sessionId}`, {
      headers: bearerHeader(token),
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}



export async function deleteVerification(token: string, id: string): Promise<void> {
  try {
    await apiClient.delete(`/verifications/${id}`, { headers: bearerHeader(token), timeout: 15_000 })
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function listResearch(
  token: string,
  options: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<import('@/types/research').ResearchListResponse> {
  try {
    const { data } = await apiClient.get<import('@/types/research').ResearchListResponse>('/research', {
      headers: bearerHeader(token),
      params: { limit: options.limit ?? 20, offset: options.offset ?? 0 },
      signal,
      timeout: 15_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function createResearch(token: string, question: string): Promise<import('@/types/research').ResearchDetail> {
  try {
    const { data } = await apiClient.post<import('@/types/research').ResearchDetail>(
      '/research',
      { question },
      { headers: bearerHeader(token), timeout: 240_000 },
    )
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function fetchResearch(token: string, id: string): Promise<import('@/types/research').ResearchDetail> {
  try {
    const { data } = await apiClient.get<import('@/types/research').ResearchDetail>(`/research/${id}`, {
      headers: bearerHeader(token),
      timeout: 20_000,
    })
    return data
  } catch (error) {
    throw normalizeApiError(error)
  }
}

export async function deleteResearch(token: string, id: string): Promise<void> {
  try {
    await apiClient.delete(`/research/${id}`, { headers: bearerHeader(token), timeout: 15_000 })
  } catch (error) {
    throw normalizeApiError(error)
  }
}
