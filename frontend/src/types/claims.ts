export type AnswerStatus = 'PENDING' | 'EXTRACTING' | 'EXTRACTED' | 'FAILED'

export type CitationStatus = 'NONE' | 'EXPLICIT' | 'AMBIGUOUS'

export type CitationAssociationStatus = 'EXPLICIT' | 'AMBIGUOUS'

export interface NonVerifiableStatement {
  text: string
  sentence_index: number
  char_start: number
  char_end: number
  reason: string
}

export interface ClaimCitation {
  id: string
  citation_index: number
  marker: string
  marker_type: 'bracketed' | 'url' | string
  reference_key: string | null
  source_url: string | null
  source_id: string | null
  association_status: CitationAssociationStatus
  ambiguity_reason: string | null
}

export interface Claim {
  id: string
  claim_index: number
  text: string
  sentence_index: number
  char_start: number
  char_end: number
  citation_status: CitationStatus
  citations: ClaimCitation[]
}

export interface AnswerSummary {
  id: string
  text_preview: string
  status: AnswerStatus
  claim_count: number
  provider: string | null
  model: string | null
  error_code: string | null
  error_message: string | null
  extracted_at: string | null
  created_at: string
  updated_at: string
}

export interface AnswerDetail extends AnswerSummary {
  original_text: string
  non_verifiable_statements: NonVerifiableStatement[]
  claims: Claim[]
}

export interface AnswerListResponse {
  items: AnswerSummary[]
  total: number
  limit: number
  offset: number
}
