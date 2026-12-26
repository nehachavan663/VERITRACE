import type { VerificationDetail } from '@/types/verification'

export type ResearchStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED'

export interface ResearchSummary {
  id: string
  question: string
  status: ResearchStatus
  draft_answer: string | null
  source_urls: string[]
  verification_session_id: string | null
  error_code: string | null
  error_message: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
}

export interface ResearchDetail extends ResearchSummary {
  search_results: Array<Record<string, unknown>>
  verification: VerificationDetail | null
}

export interface ResearchListResponse {
  items: ResearchSummary[]
  total: number
  limit: number
  offset: number
}
