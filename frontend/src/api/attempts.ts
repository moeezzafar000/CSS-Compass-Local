/** M03 practice and quiz endpoints. Types mirror backend/app/schemas/attempts.py. */
import type { Option, Page, QuestionType } from './admin'
import { apiGet, apiRequest } from './client'
import type { PaperLayout } from './mockPapers'

export type AttemptMode = 'TOPIC' | 'QUESTION_BANK' | 'MOCK_PAPER'
export type AttemptStatus =
  | 'IN_PROGRESS'
  | 'SUBMITTED'
  | 'EVALUATING'
  | 'COMPLETED'
  | 'COMPLETED_PARTIAL'
  | 'EVALUATION_FAILED'

export interface AttemptStartBody {
  mode: AttemptMode
  subject_id: string
  topic_ids?: string[]
  question_count?: number
  question_ids?: string[]
  timed: boolean
}

export type MarkingMode = 'AI_ESTIMATE' | 'AUTOMATIC' | 'FEEDBACK_ONLY' | 'REVIEWER' | 'UNMARKED'

/** One question as the student sees it: no key, no rubric. */
export interface AttemptQuestion {
  question_id: string
  version: number
  type: QuestionType
  prompt: string
  options: Option[] | null
  max_mark: number
  /** The limit the server enforces on a written answer, or null when there is none. */
  word_limit: number | null
  /** How the question is assessed (SRS 4.9.2), shown before submission. */
  marking_mode: MarkingMode
  /** A numeric short question: the server accepts only one number (D52). */
  numeric?: boolean
}

export interface SavedResponse {
  question_id: string
  answer_text: string | null
  selected_option_id: string | null
  saved_at: string
}

export interface AttemptStarted {
  id: string
  mode: AttemptMode
  subject_id: string
  topic_ids: string[]
  status: AttemptStatus
  started_at: string
  deadline: string | null
  time_limit_minutes: number | null
  revision: number
  questions: AttemptQuestion[]
  /** T5: the FPSC paper layout of a MOCK_PAPER attempt, null otherwise. */
  paper?: PaperLayout | null
}

/** API-15. `responses` lists only answered questions. */
export interface AttemptDetail extends AttemptStarted {
  responses: SavedResponse[]
  server_time: string
  submitted_at: string | null
  submission_reason: 'MANUAL' | 'DEADLINE' | null
}

export interface ResponseSaved {
  attempt_id: string
  question_id: string
  revision: number
  saved: boolean
  saved_at: string
}

export interface AttemptSubmitted {
  attempt_id: string
  status: AttemptStatus
  submission_reason: 'MANUAL' | 'DEADLINE' | null
}

/** API-40 item. `overall_mark` is null until marked: never a stand-in 0. */
export interface AttemptSummary {
  id: string
  mode: string
  subject_id: string
  status: string
  started_at: string | null
  submitted_at: string | null
  deadline: string | null
  question_count: number
  overall_mark: number | null
  max_mark: number
}

/** Exactly one answer field is sent. A null option or empty text clears the answer. */
export type ResponseBody =
  | { selected_option_id: string | null; expected_revision: number }
  | { answer_text: string; expected_revision: number }

/** API-14. */
export function startAttempt(body: AttemptStartBody) {
  return apiRequest<AttemptStarted>('POST', '/attempts', { body })
}

/** API-15. */
export function getAttempt(id: string, signal?: AbortSignal) {
  return apiGet<AttemptDetail>(`/attempts/${encodeURIComponent(id)}`, { signal })
}

/** API-16. */
export function saveResponse(
  id: string,
  questionId: string,
  body: ResponseBody,
  signal?: AbortSignal,
) {
  return apiRequest<ResponseSaved>(
    'PUT',
    `/attempts/${encodeURIComponent(id)}/responses/${encodeURIComponent(questionId)}`,
    { body, signal },
  )
}

/** API-17. */
export function submitAttempt(id: string) {
  return apiRequest<AttemptSubmitted>('POST', `/attempts/${encodeURIComponent(id)}/submit`)
}

export interface HistoryFilters {
  mode?: string
  status?: string
  page?: number
  page_size?: number
}

/** API-40. */
export function listMyAttempts(filters: HistoryFilters, signal?: AbortSignal) {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') search.set(name, String(value))
  }
  const text = search.toString()
  return apiGet<Page<AttemptSummary>>(`/me/attempts${text ? `?${text}` : ''}`, { signal })
}

/** A published study resource linked from feedback (opens /study/materials/:id). */
export interface ResourceLink {
  id: string
  title: string | null
  type: string | null
}

export type ConceptStatus = 'detected' | 'uncertain' | 'not_detected' | 'not_assessed'

/** M05 concept status. `start`/`end` index the exact passage of `answer_text`. */
export interface ConceptResult {
  id: string
  status: ConceptStatus | string
  start: number | null
  end: number | null
  description?: string | null
  caution?: boolean
  resource_links?: ResourceLink[]
}

export interface Gap {
  concept_id: string
  description: string
  status: string
  message: string
  resource_links: ResourceLink[]
  no_resource_available: boolean
}

export interface AssessmentInfo {
  evaluation_status?: string | null
  reasons?: { code: string; detail: string }[]
  guidance: string | null
  versions?: Record<string, string | number | null> | null
}

export interface WritingCheckRow {
  id?: string
  label: string
  value: string
  status: 'ok' | 'advise' | 'info' | string
  detail: string
}

/** Advisory counts and layout checks. Never a mark. */
export interface WritingCheck {
  version?: string
  kind: 'ESSAY' | 'PRECIS' | 'ANSWER' | string
  word_count: number
  word_limit: number | null
  checks: WritingCheckRow[]
  outline: string[]
  method?: string
}

/** API-18 item. `mark` is null whenever no real mark exists; `item_status` says why. */
export interface ResultItem {
  passages?: { quote: string; start: number; end: number; heading: string; advice: string }[]
  next_step?: string
  question_id: string
  type: QuestionType
  method: string
  item_status: string | null
  mark: number | null
  max_mark: number
  feedback: string[]
  prompt: string | null
  options: Option[] | null
  selected_option_id: string | null
  answer_text: string | null
  correct_option_id?: string | null
  /** MCQ only (A1.14), sent with the marked results and never earlier. Null when none was written. */
  explanation?: string | null
  accepted_answers?: string[] | null
  /** SHORT only: the declared tolerance for a numeric answer, null when exact. */
  tolerance?: number | null
  model_answer?: string | null
  concepts?: ConceptResult[]
  coverage_index?: number | null
  index_status?: string
  gaps?: Gap[]
  resource_links?: ResourceLink[]
  assessment?: AssessmentInfo | null
  writing_check?: WritingCheck | null
}

/** API-18. While not marked, `items` is [] and `overall_mark` null (never a stand-in 0). */
export interface AttemptResults {
  attempt_id: string
  status: AttemptStatus
  evaluation_revision?: number
  items: ResultItem[]
  overall_mark: number | null
  max_mark: number
  message: string
  submitted_at: string | null
  evaluated_at: string | null
}

export function getAttemptResults(id: string, signal?: AbortSignal) {
  return apiGet<AttemptResults>(`/attempts/${encodeURIComponent(id)}/results`, { signal })
}

export interface DraftPreview {
  mark?: number | null
  change: string
  next_step: string
  passages: NonNullable<ResultItem['passages']>
  resource_links: ResourceLink[]
}

export function compareDraft(attempt: string, question: string, draft: string) {
  return apiRequest<DraftPreview>(
    'POST',
    '/attempts/' +
      encodeURIComponent(attempt) +
      '/questions/' +
      encodeURIComponent(question) +
      '/preview',
    { body: { draft } },
  )
}
