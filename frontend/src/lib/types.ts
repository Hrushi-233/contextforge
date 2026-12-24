// TypeScript types mirroring the ContextForge backend API responses.

export interface User {
  id: number
  email: string
  full_name: string
  role: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export interface Workspace {
  id: number
  name: string
  description: string
  created_by: number
  created_at: string
  role: string
}

export interface Member {
  id: number
  user_id: number
  email: string
  full_name: string
  role: string
  created_at: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface DocumentSummary {
  id: number
  workspace_id: number
  filename: string
  title: string
  authors: string | null
  publication_year: number | null
  doc_type: string | null
  page_count: number | null
  file_size: number | null
  status: string
  processing_warning: string | null
  error_message: string | null
  chunk_count: number | null
  embedding_model: string | null
  created_at: string | null
  updated_at: string | null
}

export interface UploadResult {
  ok: boolean
  document?: DocumentSummary
  filename?: string
  error?: string
}

export interface Conversation {
  id: number
  workspace_id: number
  title: string
  created_at: string | null
  updated_at: string | null
}

export interface Citation {
  id: number
  source_label: string
  document_id: number | null
  chunk_id: number | null
  page_number: number | null
  section_heading: string | null
  quote: string | null
  is_valid: number | null
  validation_notes: string | null
}

export interface Message {
  id: number
  role: string
  content: string
  provider: string | null
  model: string | null
  prompt_version: string | null
  workflow: string | null
  retrieval_strategy: string | null
  retrieved_count: number | null
  context_size: number | null
  latency_ms: number | null
  token_usage: Record<string, number> | null
  cost_estimate_usd: number | null
  abstained: boolean
  trace_id: string | null
  created_at: string | null
  citations: Citation[]
}

export interface EvidenceChunk {
  source_label?: string
  chunk_uid?: string
  chunk_id?: number
  document_id: number
  doc_title?: string
  page_number?: number | null
  section_heading?: string | null
  text?: string
  score?: number | null
  dense_score?: number | null
  sparse_score?: number | null
  rrf_score?: number | null
  rerank_score?: number | null
}

export interface CitationCheck {
  marker?: string
  label?: string
  valid: boolean
  notes?: string[]
}

export interface CitationReport {
  valid_count?: number
  invalid_count?: number
  checks?: CitationCheck[]
}

export interface ProviderStatus {
  effective_provider: string
  model?: string
  mocked?: boolean
  [k: string]: unknown
}

export interface QueryResponse {
  conversation: Conversation
  message: Message
  intent: string | null
  plan_notes: string[]
  retrieval: Record<string, unknown>
  context_notes: string[]
  citation_report: CitationReport
  tool_calls: { name: string; ok?: boolean; latency_ms?: number }[]
  generation_warnings: string[]
  sufficiency_notes: string[]
  evidence: EvidenceChunk[]
  abstained: boolean
  workflow_latency_ms: number | null
  provider: ProviderStatus
}

export interface StrategyInfo {
  id: string
  label: string
  description: string
}

export interface RetrievalResponse {
  strategy: string
  query?: string
  chunks: RetrievedChunk[]
  dense_latency_ms?: number
  sparse_latency_ms?: number
  fusion_latency_ms?: number
  rerank_latency_ms?: number
  total_latency_ms?: number
  candidate_counts?: Record<string, number>
  stage_timings_ms?: Record<string, number>
  notes?: string[]
  index_stats?: Record<string, unknown>
  provider?: ProviderStatus
  [k: string]: unknown
}

export interface RetrievedChunk {
  chunk_uid: string
  chunk_id: number
  document_id: number
  doc_title?: string
  text?: string
  page_number?: number | null
  section_heading?: string | null
  score?: number | null
  dense_score?: number | null
  sparse_score?: number | null
  rrf_score?: number | null
  rerank_score?: number | null
  rank?: number
}

export interface Dashboard {
  total_documents: number
  processed_documents: number
  indexed_chunks: number
  research_conversations: number
  assistant_messages: number
  generated_surveys: number
  generated_reports: number
  evaluation_runs: number
  recent_activity: {
    kind: string
    status: string
    latency_ms: number | null
    strategy: string | null
    created_at: string | null
    citation_failures: number | null
  }[]
}

export interface Trace {
  id?: number
  request_id?: string
  trace_id?: string
  workflow: string | null
  provider: string | null
  retrieval_strategy: string | null
  retrieved_count: number | null
  latency_ms: number | null
  citation_failures: number | null
  status: string
  error: string | null
  created_at: string | null
  tool_calls?: unknown
  tool_latencies_ms?: Record<string, number> | null
  [k: string]: unknown
}

export interface Feedback {
  id?: number
  category: string
  answer_usefulness: number | null
  citation_usefulness: number | null
  retrieval_relevance: number | null
  ease_of_use: number | null
  survey_quality: number | null
  missing_features: string | null
  reported_errors: string | null
  comment: string | null
  created_at?: string | null
}

export interface Survey {
  id: number
  workspace_id: number
  title: string
  status: string
  rows: Record<string, unknown>[]
  warnings: string[]
  error: string | null
  created_at: string | null
  updated_at: string | null
  field_titles: Record<string, string>
}

export interface Report {
  id: number
  workspace_id: number
  title: string
  status: string
  content_md: string | null
  document_ids: number[]
  warnings: string[]
  error: string | null
  created_at: string | null
  updated_at: string | null
}

export interface EvalRun {
  id: number
  workspace_id: number
  dataset: string
  strategy: string
  prompt_version: string | null
  mode: string
  model: string | null
  config: Record<string, unknown> | null
  status: string
  error: string | null
  aggregate_metrics: Record<string, unknown> | null
  started_at: string | null
  finished_at: string | null
}

export interface EvalResultRow {
  id: number
  case_uid: string
  category: string
  question: string
  metrics: Record<string, number | string | boolean | null> | null
  answer?: string | null
  latency_ms?: number | null
  [k: string]: unknown
}

export interface EvalResultsResponse {
  run: EvalRun
  results: EvalResultRow[]
  failure_count?: number
  failures?: {
    case_uid: string
    category: string
    question: string
    reasons: string[]
    metrics: Record<string, unknown>
  }[]
  [k: string]: unknown
}

export interface ComparisonResult {
  dimensions?: Record<string, string>
  dimension_titles?: Record<string, string>
  documents?: { id: number; title: string }[]
  rows?: Record<string, unknown>[]
  matrix?: Record<string, unknown>
  warnings?: string[]
  [k: string]: unknown
}
