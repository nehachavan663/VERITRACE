export type VerificationStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED'

export type VerificationVerdict =
  | 'SUPPORTED'
  | 'CONTRADICTED'
  | 'UNSUPPORTED'
  | 'INSUFFICIENT_EVIDENCE'

export type EvidenceStance = 'SUPPORTS' | 'CONTRADICTS' | 'NEUTRAL'

export interface EvidenceProvenance {
  type: 'page_evidence' | 'quoted_source_mentioned'
  mentioned_source_name: string | null
  note: string | null
}

export interface EvidencePassage {
  id: string
  source_id: string | null
  evidence_index: number
  source_url: string
  source_title: string | null
  passage_text: string
  quote_text: string | null
  char_start: number | null
  char_end: number | null
  page_start: number | null
  page_end: number | null
  stance: EvidenceStance
  quote_verified: boolean
  provenance?: EvidenceProvenance | null
}

export interface ClaimVerification {
  id: string
  claim_id: string
  claim_index: number
  claim_text: string
  verdict: VerificationVerdict
  confidence: number
  explanation: string
  citation_summary: {
    claim_citation_status?: string
    citation_urls?: string[]
    has_citations?: boolean
  }
  evidence_passages: EvidencePassage[]
}

export interface VerificationSummary {
  id: string
  answer_id: string
  status: VerificationStatus
  claim_count: number
  supported_count: number
  contradicted_count: number
  unsupported_count: number
  insufficient_count: number
  error_code: string | null
  error_message: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
  answer_preview: string | null
}

export interface VerificationDetail extends VerificationSummary {
  original_text: string
  claim_verifications: ClaimVerification[]
}

export interface VerificationListResponse {
  items: VerificationSummary[]
  total: number
  limit: number
  offset: number
}
