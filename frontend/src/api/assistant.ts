/** M08 API-25. Types mirror backend/app/schemas/assistant.py. */
import { apiGet, apiRequest } from './client'

export type GuidanceMode = 'EXPLAIN' | 'OUTLINE' | 'IMPROVE'

export const MAX_QUERY_CHARS = 1000
export const MAX_DRAFT_WORDS = 600

export interface GuidanceRequest {
  topic_id: string
  query: string
  context_resource_id?: string
  mode: GuidanceMode
  draft_text?: string
}

/** Points into a published resource's body: body_markdown[start:end]. */
export interface Citation {
  field?: 'body' | 'file'
  resource_id: string
  title: string
  revision?: number
  start?: number
  end?: number
}

export interface Passage extends Citation {
  type: string
  excerpt: string
  /** Similarity to the question: a retrieval score, never a mark. */
  score?: number
}

export interface OutlinePoint {
  text: string
  citation: Citation
}

export interface Outline {
  template_id?: string
  template_version?: number
  title: string
  note: string
  sections: { heading: string; guidance: string; points: OutlinePoint[] }[]
}

export interface Suggestion {
  rule_id?: string
  title: string
  message: string
  resource: Citation | null
}

export interface Guidance {
  reading?: { resource_id: string; title: string }
  lead?: string
  lead_citation?: Citation
  support?: OutlinePoint[]
  status: 'OK' | 'NO_CONTEXT'
  mode: GuidanceMode
  output_label: 'Retrieved guidance'
  guidance: string
  topic: { id: string; name: string; subject_id: string; subject_name: string | null }
  passages: Passage[]
  citations: Citation[]
  outline: Outline | null
  suggestions: Suggestion[]
  method?: string
  retrieval?: { threshold: number; best_score: number | null; model_hash: string }
}

export function getAssistantReadings(topic: string, signal?: AbortSignal) {
  return apiGet<{ resource_id: string; title: string }[]>(
    '/assistant/readings?topic_id=' + encodeURIComponent(topic),
    { signal },
  )
}

export function askForGuidance(body: GuidanceRequest) {
  return apiRequest<Guidance>('POST', '/assistant/guidance', { body })
}
