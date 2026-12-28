/** T5 mock papers. Types mirror backend/app/schemas/mock_papers.py. */
import { apiGet, apiRequest } from './client'

/** One part of the paper. `attempt` questions count; the server refuses one more answer. */
export interface PaperSection {
  key: string
  title: string
  instructions: string[]
  question_ids: string[]
  /** Paper numbering in step with `question_ids`: "1 (i)" for MCQs, then "2", "3" ... */
  numbers: string[]
  question_count: number
  attempt: number
  compulsory: boolean
  max_mark: number
  /** Own time limit (Part I). `closes_at` is when it is collected. */
  minutes: number | null
  closes_at: string | null
  /** The part that must close before this one opens. */
  opens_after: string | null
}

export interface PaperLayout {
  title: string
  instructions: string[]
  total_marks: number
  total_minutes: number
  /** False when the bank is too small for the real layout (`notes` says what changed). */
  full_size: boolean
  notes: string[]
  sections: PaperSection[]
}

export interface PaperPreview {
  subject_id: string
  layout: PaperLayout
}

export interface SectionClosed {
  attempt_id: string
  section_key: string
  closes_at: string
  revision: number
}

export interface PaperQuestionResult {
  question_id: string
  number: string
  answered: boolean
  counted: boolean
  mark: number | null
  max_mark: number
  item_status: string | null
  /** The question type from the frozen snapshot. */
  type: string | null
}

/** `mark` is null until every counted answer has a real mark: never a stand-in 0. */
export interface PaperSectionResult {
  key: string
  title: string
  attempt: number
  answered: number
  unanswered_required: number
  awaiting_mark: number
  mark: number | null
  max_mark: number
  questions: PaperQuestionResult[]
  /** A1.18: the marks that exist in this part, out of what they are worth (null: none yet). */
  marked_mark: number | null
  marked_max: number
  /** Answers that count but have no mark yet (writing, review, failed): never zeros. */
  unmarked: number
  unmarked_max: number
}

/** A1.18: the provisional subtotal, with its own denominator. Not a total, not a prediction. */
export interface PaperSubtotal {
  mark: number | null
  max_mark: number
  unmarked_questions: number
  unmarked_max: number
  /** For example "8/10 objective marks · writing unmarked". */
  summary: string
}

export interface PaperResults {
  attempt_id: string
  status: string
  title: string
  total_mark: number | null
  total_max: number
  message: string
  sections: PaperSectionResult[]
  /** Null until the paper is marked. */
  subtotal: PaperSubtotal | null
}

export function getPaperPreview(subjectId: string, signal?: AbortSignal) {
  return apiGet<PaperPreview>(`/mock-papers/${encodeURIComponent(subjectId)}`, { signal })
}

/** Hand in a timed part (Part I) early. The attempt's revision changes. */
export function closeSection(attemptId: string, sectionKey: string) {
  return apiRequest<SectionClosed>(
    'POST',
    `/attempts/${encodeURIComponent(attemptId)}/sections/${encodeURIComponent(sectionKey)}/close`,
  )
}

export function getPaperResults(attemptId: string, signal?: AbortSignal) {
  return apiGet<PaperResults>(`/attempts/${encodeURIComponent(attemptId)}/paper-results`, {
    signal,
  })
}
