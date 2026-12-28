/** M06 API-22. Types mirror backend/app/schemas/trends.py. */
import { apiGet, apiRequest } from './client'

/** FR-031: the paper year and question number behind a count. */
export interface SourceQuestion {
  year: number
  /** Null only for older records that were imported without a number. */
  question_no: number | null
  /** FR-032: topics the question is tagged with. Above 1, it counts under each. */
  topic_count: number
}

export interface PaperInventory {
  year: number
  questions: number
  /** Recency weight 1 / (1 + latest paper year - year): the input to R. */
  weight: number
  /** D53: how many questions the real paper had, or null when not recorded. */
  expected_questions: number | null
}

/** D53: a paper the inventory marks as not obtainable. */
export interface UnavailablePaper {
  year: number
  reason: string
}

export interface TrendItem {
  topic_id: string
  name: string
  /** Papers in which the topic appeared, counted once per paper. */
  count: number
  years: number[]
  /** Latest paper in which the topic appeared. */
  last_year: number
  /** F: papers with the topic / papers counted. */
  frequency: number
  /** R: weight of the papers with the topic / weight of all papers. */
  recency: number
  /** 1 is highest H. Ties break by paper count, then topic code. */
  rank: number
  /** H = 0.7 F + 0.3 R. */
  score: number
  questions: SourceQuestion[]
}

export interface Trends {
  rule_version: string
  papers_counted: number
  questions_counted: number
  paper_years: number[]
  min_papers: number
  /** False below min_papers: still ranked, but the small-inventory warning is shown. */
  enough_data: boolean
  message: string
  papers: PaperInventory[]
  /** Years with no paper between the first and last one counted. */
  missing_years: number[]
  unavailable: UnavailablePaper[]
  /** FR-032: questions tagged with more than one topic. */
  multi_topic_questions: number
  limitations: string[]
  items: TrendItem[]
}

export function getTrends(subjectId: string, signal?: AbortSignal) {
  const search = new URLSearchParams({ subject_id: subjectId })
  return apiGet<Trends>(`/topics/trends?${search}`, { signal })
}

// --- D53 paper inventory (admin) -------------------------------------------------------------

export type PaperStatus = 'RECORDED' | 'UNAVAILABLE'

export interface PaperRecord {
  subject_id: string
  year: number
  status: PaperStatus
  expected_questions: number | null
  reason: string | null
  updated_at: string
}

export interface PaperRecordInput {
  status: PaperStatus
  expected_questions?: number | null
  reason?: string | null
}

const inventoryPath = (subjectId: string, year?: number) =>
  `/admin/paper-inventory/${encodeURIComponent(subjectId)}${year === undefined ? '' : `/${year}`}`

export function listPaperRecords(subjectId: string, signal?: AbortSignal) {
  return apiGet<PaperRecord[]>(inventoryPath(subjectId), { signal })
}

export function savePaperRecord(subjectId: string, year: number, body: PaperRecordInput) {
  return apiRequest<PaperRecord>('PUT', inventoryPath(subjectId, year), { body })
}

export function deletePaperRecord(subjectId: string, year: number) {
  return apiRequest<void>('DELETE', inventoryPath(subjectId, year))
}
