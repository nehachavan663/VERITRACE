import axios from 'axios'

import type { LivenessResponse, ReadinessResponse } from '@/types/health'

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
