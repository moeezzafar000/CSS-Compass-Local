/** M04 API-20. Types mirror backend/app/schemas/recommendations.py. */
import type { QuestionType } from './admin'
import { apiGet } from './client'

export type Reason = 'WEAK_TOPIC' | 'NOT_PRACTISED' | 'TYPE_WEAKNESS'
export type RecLabel = 'NEEDS_PRACTICE' | 'DEVELOPING' | 'STRONG' | 'INSUFFICIENT_EVIDENCE'

export interface RankedResource {
  id: string
  type: 'NOTE' | 'PAPER' | 'MODEL_ANSWER' | 'BOOK' | 'ARTICLE' | 'VIDEO'
  title: string
  subject_id: string
  topic_ids: string[]
  year: number | null
  has_file: boolean
  bookmarked: boolean
  /** Null on a cold start. */
  rank: number | null
  inputs: { need: number; type_match: number; not_opened: number } | null
}

/** Body hint for starting practice on a topic: /practice?subject=..&topic=.. */
export interface PracticeHint {
  subject_id: string
  topic_ids: string[]
}

export interface RecommendationItem {
  practice_available?: boolean | null
  topic_id: string
  topic_name: string | null
  subject_id: string
  subject_name: string | null
  reason: Reason
  label: RecLabel | null
  evidence_count: number
  method: 'OBJECTIVE' | 'REVIEWER' | null
  /** Null when there is no evidence: never a fallback 0. */
  smoothed_score: number | null
  s_rank: number
  focus_question_type: QuestionType | null
  practice: PracticeHint
  resources: RankedResource[]
}

/** D40 "Review this concept": a point not detected in the latest written answer. Advisory. */
export interface ReviewResource {
  id: string
  type: RankedResource['type']
  title: string
  subject_id: string
  topic_ids: string[]
}

export interface ConceptReview {
  reason: 'CONCEPT_NOT_DETECTED'
  message: string
  question_id: string
  question_prompt: string | null
  subject_id: string
  subject_name: string | null
  topic_ids: string[]
  concept_id: string
  concept_description: string | null
  attempt_id: string
  evaluation_revision: number
  answered_at: string
  /** Published notes the rubric links to this point; empty when none is published. */
  resources: ReviewResource[]
  no_resource_available: boolean
}

export interface Recommendations {
  rule_version: string
  cold_start: boolean
  message: string
  items: RecommendationItem[]
  /** Separate from `items`: never part of the topic rule. Absent from older servers. */
  concept_reviews?: ConceptReview[]
  /** A1.19: the stored record of this answer. Null only when it could not be stored. */
  snapshot_id: string | null
  recorded_at: string | null
}

export interface RecommendationFilters {
  subject_id?: string
  question_type?: string
}

export function getRecommendations(filters: RecommendationFilters, signal?: AbortSignal) {
  const search = new URLSearchParams()
  if (filters.subject_id) search.set('subject_id', filters.subject_id)
  if (filters.question_type) search.set('question_type', filters.question_type)
  const text = search.toString()
  return apiGet<Recommendations>(`/me/recommendations${text ? `?${text}` : ''}`, { signal })
}

export type NextActionState = 'RESOURCE' | 'NO_RESOURCE' | 'NONE'

/** M12 FR-070 `GET /me/next-action`. `item.resources` is empty exactly when NO_RESOURCE. */
export interface NextAction {
  state: NextActionState
  message: string
  rule_version: string
  cold_start: boolean
  item: RecommendationItem | null
  /** NO_RESOURCE only: the first recommendation that does have material. */
  alternative: RecommendationItem | null
  practice_questions: number
}

export function getNextAction(signal?: AbortSignal) {
  return apiGet<NextAction>('/me/next-action', { signal })
}

/** A1.19 (FR-064): a stored record of why a recommendation was made, as it was made. */
export interface RecordScope {
  subject_id: string | null
  question_type: QuestionType | null
  from: string | null
  to: string | null
}

export interface RecordedResource {
  resource_id: string
  type: RankedResource['type']
  /** The resource's revision when it was ranked. */
  revision: number | null
  rank: number | null
  inputs: { need: number; type_match: number; not_opened: number } | null
  /** False when the resource has been withdrawn since: no title and no link are shown. */
  available: boolean
  title: string | null
  /** True when the resource was edited after it was ranked. */
  changed: boolean
}

export interface EvidenceRef {
  attempt_id: string
  evaluation_revision: number
  question_id: string
}

export interface RecordedItem {
  position: number
  topic_id: string
  topic_name: string | null
  subject_id: string
  subject_name: string | null
  reason: Reason
  label: RecLabel | null
  method: 'OBJECTIVE' | 'REVIEWER' | null
  evidence_count: number
  smoothed_score: number | null
  s_rank: number
  focus_question_type: QuestionType | null
  practice: PracticeHint
  evidence: EvidenceRef[]
  resources: RecordedResource[]
}

export interface RecordedConceptReview {
  position: number
  reason: 'CONCEPT_NOT_DETECTED'
  question_id: string
  subject_id: string
  subject_name: string | null
  concept_id: string
  concept_description: string | null
  attempt_id: string
  evaluation_revision: number
  resources: RecordedResource[]
}

export interface RecommendationRecord {
  id: string
  created_at: string
  rule_version: string
  schema_version: number
  cold_start: boolean
  message: string
  scope: RecordScope
  items: RecordedItem[]
  /** Schema 2 (D40). Records of schema 1 have none. */
  concept_reviews?: RecordedConceptReview[]
}

export interface RecordSummary {
  id: string
  created_at: string
  rule_version: string
  cold_start: boolean
  message: string
  scope: RecordScope
  suggestions: number
}

export interface RecordPage {
  items: RecordSummary[]
  page: number
  page_size: number
  total: number
}

export function getRecommendationRecords(page: number, signal?: AbortSignal) {
  return apiGet<RecordPage>(`/me/recommendations/records?page=${page}&page_size=20`, { signal })
}

export function getRecommendationRecord(id: string, signal?: AbortSignal) {
  return apiGet<RecommendationRecord>(`/me/recommendations/records/${encodeURIComponent(id)}`, {
    signal,
  })
}
