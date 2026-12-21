export interface ConversationSummary {
  id: string
  title: string
  updated_time: string
}

export interface HistoryGroup {
  label: string
  conversation_ids: string[]
}

export interface ConversationListResponse {
  current_id: string
  conversations: ConversationSummary[]
  groups: HistoryGroup[]
}

export interface ProgressLog {
  title: string
  detail?: string
  status?: 'active' | 'done' | 'failed' | string
  elapsed_sec?: number
  badge?: string
}

export interface ProgressState {
  macro_step?: number
  progress_pct?: number
  started_ms?: number
  logs?: ProgressLog[]
  done?: boolean
  failed?: boolean
  total_sec?: number
  steps?: [string, string, string][]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content?: string
  failed?: boolean
  progress?: ProgressState | null
  title?: string
  detail?: string
  stage?: string
  exc_name?: string
  raw?: string
}

export interface ConversationDetail {
  id: string
  title: string
  updated_time: string
  messages: ChatMessage[]
}

export interface DocumentItem {
  source: string
  chunk_count: number
  create_time: string
}

export interface IngestStatus {
  job_id: string
  running: boolean
  total: number
  done: number
  current: string | null
  results: { name: string; ok: boolean; result: string }[]
}

export interface ParamConfig {
  retrieve_k: number
  rerank_k: number
  rerank_score_min: number
  chunk_size: number
  chunk_overlap: number
  embedding_model_name: string
  embedding_dimensions: number
  chroma_space: string
  chat_model_name: string
  read_only: boolean
  note: string
}

export interface KeyStatus {
  name: string
  env: string
  configured: boolean
  masked: string
  note: string
}