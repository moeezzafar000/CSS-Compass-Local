/** M12 analytics endpoints. Types mirror backend/app/schemas/analytics.py. */
import type { ContentStatus, QuestionType } from './admin'
import { apiGet } from './client'

export type MethodFamily = 'OBJECTIVE' | 'REVIEWER' | 'SEMANTIC' | 'PROMPT'
export type TopicLabel = 'NEEDS_PRACTICE' | 'DEVELOPING' | 'STRONG' | 'INSUFFICIENT_EVIDENCE'

export interface WritingTotals {
  count: number
  earned: number
  possible: number
  pct: number | null
}
export interface ByMethod {
  guided?: WritingTotals
  prompt?: WritingTotals
  objective: { attempted: number; correct: number; pct: number | null; scale: string }
  semantic: { evaluated: number; mean_coverage: number | null; scale: string }
  reviewer: { reviewed: number; pending: number; mean_pct: number | null; scale: string }
}

export interface TopicRow {
  topic_id: string
  name: string
  attempts: number
  distinct_questions: number
  pct: number | null
  label: TopicLabel
  method: 'OBJECTIVE' | 'REVIEWER'
}

export interface TypeRow {
  question_type: QuestionType
  method_family: MethodFamily
  attempts: number
  scored: number
  awaiting_review: number
  pct: number | null
}

export interface TrendPoint {
  /** The Monday of an Asia/Karachi week, "2026-12-07". */
  week: string
  method_family: MethodFamily
  n: number
  pct: number
  config_note: 'RUBRIC_CHANGED' | null
}

export interface MyAnalytics {
  attempts?: number
  answers?: number
  by_subject?: { subject_id: string; by_method: ByMethod }[]
  by_method: ByMethod
  by_topic: TopicRow[]
  by_type: TypeRow[]
  over_time: TrendPoint[]
  empty: boolean
  generated_at: string
}

export interface TopResource {
  resource_id: string
  title: string
  opens: number
}

export interface AdminAnalytics {
  active_users: number
  attempts_started: number
  attempts_submitted: number
  evaluations_failed: number
  content_by_status: Record<ContentStatus, number>
  resource_opens: { OPENED: number; DOWNLOADED: number }
  top_resources: TopResource[]
  range: { from: string | null; to: string | null }
  generated_at: string
}

export interface DateFilters {
  from?: string
  to?: string
}

export interface MyFilters extends DateFilters {
  subject_id?: string
  question_type?: string
}

function withQuery(path: string, params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(params)) {
    if (value) search.set(name, value)
  }
  const text = search.toString()
  return text ? `${path}?${text}` : path
}

/** API-21. */
export function getMyAnalytics(filters: MyFilters, signal?: AbortSignal) {
  return apiGet<MyAnalytics>(withQuery('/me/analytics', { ...filters }), { signal })
}

/** API-38. */
export function getAdminAnalytics(filters: DateFilters, signal?: AbortSignal) {
  return apiGet<AdminAnalytics>(withQuery('/admin/analytics', { ...filters }), { signal })
}
