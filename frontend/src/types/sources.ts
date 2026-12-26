export type SourceStatus =
  | 'PENDING'
  | 'FETCHING'
  | 'EXTRACTED'
  | 'PARTIALLY_EXTRACTED'
  | 'BLOCKED'
  | 'UNSUPPORTED'
  | 'FAILED'

export interface SourceChunk {
  id: string
  chunk_index: number
  text: string
  char_start: number
  char_end: number
  page_start: number | null
  page_end: number | null
}

export interface SourceSummary {
  id: string
  original_url: string
  normalized_url: string
  final_url: string | null
  domain: string
  status: SourceStatus
  content_type: string | null
  title: string | null
  author: string | null
  published_date: string | null
  language: string | null
  canonical_url: string | null
  site_name: string | null
  page_count: number | null
  error_code: string | null
  error_message: string | null
  fetched_at: string | null
  extracted_at: string | null
  created_at: string
  updated_at: string
}

export interface SourceDetail extends SourceSummary {
  extracted_text: string | null
  content_hash: string | null
  chunks: SourceChunk[]
}

export interface SourceListResponse {
  items: SourceSummary[]
  total: number
  limit: number
  offset: number
}

export interface SubmitSourceResult {
  source: SourceDetail
  created: boolean
}
