/** M10 admin endpoints. Types mirror backend/app/schemas/{content,resources,questions,files}.py. */
import type { SafeUser } from './auth'
import { apiGet, apiRequest } from './client'

export const CONTENT_STATUSES = [
  'DRAFT',
  'PENDING_REVIEW',
  'PUBLISHED',
  'REJECTED',
  'WITHDRAWN',
] as const
export type ContentStatus = (typeof CONTENT_STATUSES)[number]

export const RESOURCE_TYPES = ['NOTE', 'PAPER', 'MODEL_ANSWER', 'BOOK', 'ARTICLE', 'VIDEO'] as const
export type ResourceType = (typeof RESOURCE_TYPES)[number]

export const QUESTION_TYPES = [
  'MCQ',
  'SHORT',
  'DESCRIPTIVE',
  'ANALYTICAL',
  'COMPREHENSION',
  'ESSAY',
  'PRECIS',
] as const
export type QuestionType = (typeof QUESTION_TYPES)[number]

export type ReviewDecision = 'SUBMIT' | 'APPROVE' | 'REJECT' | 'WITHDRAW' | 'RESTORE'
export type ContentType = 'resource' | 'question' | 'article' | 'rubric'

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

/** FR-062: one chapter of a book. `pages` is left out when not recorded. */
export interface Chapter {
  title: string
  pages?: string
}

/** API-42. Carries no file key, body or URLs. */
export interface MaterialCard {
  id: string
  type: ResourceType
  title: string
  subject_id: string
  topic_ids: string[]
  year: number | null
  /** Who wrote it, when recorded (FR-060). Null means not recorded. */
  author?: string | null
  source_id: string
  has_file: boolean
  status: ContentStatus
  revision: number
  updated_at: string
}

/** API-54: the saved content as well. Never the file key; `has_file` says one exists. */
export interface MaterialDetail extends MaterialCard {
  body_markdown: string | null
  video_url: string | null
  canonical_url: string | null
  /** BOOK only (FR-062). Empty when none are recorded. */
  chapters?: Chapter[]
}

export interface MaterialFields {
  title: string
  subject_id: string
  topic_ids: string[]
  source_id: string
  year?: number | null
  file_key?: string
  /** null clears a saved value (API-27). */
  body_markdown?: string | null
  video_url?: string | null
  canonical_url?: string | null
  /** null clears a saved value (API-27). */
  author?: string | null
  /** BOOK only. null clears the list. */
  chapters?: Chapter[] | null
}

export type MaterialCreate = MaterialFields & { type: ResourceType }
export type MaterialUpdate = Partial<MaterialFields> & { expected_revision: number }

export interface MaterialState {
  id: string
  revision: number
  status: ContentStatus
}

export interface FileStored {
  file_key: string
  size_bytes: number
  sha256: string
  /** Characters of text read from the PDF; 0 means a scan with no text layer. */
  text_chars?: number
}

export interface Option {
  id: string
  text: string
}

export type QuestionKey =
  | { option_id: string; explanation?: string }
  | { accepted_answers: string[]; tolerance?: number }
  | { model_answer: string | null }

export interface QuestionFields {
  prompt: string
  subject_id: string
  topic_ids: string[]
  source_id: string
  max_mark: number
  options?: Option[]
  key: QuestionKey
  rubric_version_id?: string
  word_limit?: number | null
  /** M06 FR-031: set only for a question taken from an examination paper. */
  past_paper?: PastPaper
}

export interface PastPaper {
  year: number
  question_no: number
}

export type QuestionCreate = QuestionFields & { type: QuestionType }
export type QuestionUpdate = Partial<QuestionFields> & { expected_revision: number }

/** API-44. */
export interface QuestionSummary {
  id: string
  question_id: string
  version: number
  type: QuestionType
  status: ContentStatus
  prompt_preview: string
  updated_at: string | null
  past_paper: { year: number; question_no: number | null } | null
}

/** API-45. */
export interface QuestionDetail {
  id: string
  question_id: string
  version: number
  type: QuestionType
  prompt: string
  subject_id: string
  topic_ids: string[]
  options: Option[] | null
  key: {
    option_id?: string
    /** MCQ only (A1.14): why the right option is right. Absent when none was written. */
    explanation?: string | null
    accepted_answers?: string[]
    /** SHORT only: declared absolute tolerance for a numeric answer (FR-049). */
    tolerance?: number | null
    model_answer?: string | null
  }
  rubric_version_id: string | null
  max_mark: number
  word_limit: number | null
  assessment_mode: string
  source_id: string
  generated: boolean
  generator?: string | null
  past_paper?: { year: number; question_no: number | null } | null
  status: ContentStatus
  revision: number
}

export const PAGE_SIZE = 20

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(name, String(value))
  }
  return search.toString()
}

export interface ListFilters {
  status?: string
  type?: string
  topic_id?: string
  page: number
}

/** API-42. */
export function listMaterials(filters: ListFilters, signal?: AbortSignal) {
  const search = query({ ...filters, page_size: PAGE_SIZE })
  return apiGet<Page<MaterialCard>>(`/admin/materials?${search}`, { signal })
}

/** API-54. */
export function getMaterial(id: string, signal?: AbortSignal) {
  return apiGet<MaterialDetail>(`/admin/materials/${encodeURIComponent(id)}`, { signal })
}

/** API-26. */
export function createMaterial(body: MaterialCreate) {
  return apiRequest<MaterialState>('POST', '/admin/materials', { body })
}

/** API-27. */
export function updateMaterial(id: string, body: MaterialUpdate) {
  return apiRequest<MaterialState>('PATCH', `/admin/materials/${encodeURIComponent(id)}`, { body })
}

/** API-43. */
export function withdrawMaterial(id: string, body: { expected_revision: number; reason: string }) {
  return apiRequest<void>('DELETE', `/admin/materials/${encodeURIComponent(id)}`, { body })
}

/** API-28. */
export function uploadPdf(file: File) {
  const form = new FormData()
  form.append('file', file)
  return apiRequest<FileStored>('POST', '/admin/files', { body: form })
}

/** API-44. */
export function listQuestions(filters: ListFilters, signal?: AbortSignal) {
  const search = query({ ...filters, page_size: PAGE_SIZE })
  return apiGet<Page<QuestionSummary>>(`/admin/questions?${search}`, { signal })
}

/** API-45. */
export function getQuestion(id: string, signal?: AbortSignal) {
  return apiGet<QuestionDetail>(`/admin/questions/${encodeURIComponent(id)}`, { signal })
}

/** API-29. */
export function createQuestion(body: QuestionCreate) {
  return apiRequest<{ id: string; version: number }>('POST', '/admin/questions', { body })
}

/** API-46: writes a new version, with a new id. */
export function reviseQuestion(id: string, body: QuestionUpdate) {
  return apiRequest<{ id: string; version: number }>(
    'PATCH',
    `/admin/questions/${encodeURIComponent(id)}`,
    { body },
  )
}

/** API-32. */
export function reviewContent(
  type: ContentType,
  id: string,
  body: { decision: ReviewDecision; expected_revision: number; reason?: string },
) {
  return apiRequest<MaterialState>(
    'POST',
    `/admin/content/${type}/${encodeURIComponent(id)}/review`,
    { body },
  )
}

export const USER_STATUSES = ['ACTIVE', 'INACTIVE', 'PENDING_DELETION'] as const

/** API-51. */
export function listUsers(filters: { status?: string; page: number }, signal?: AbortSignal) {
  const search = query({ ...filters, page_size: PAGE_SIZE })
  return apiGet<Page<SafeUser>>(`/admin/users?${search}`, { signal })
}

/** API-35. Deactivating also ends the account's sessions. */
export function setUserStatus(id: string, status: 'ACTIVE' | 'INACTIVE') {
  return apiRequest<SafeUser>('PATCH', `/admin/users/${encodeURIComponent(id)}/status`, {
    body: { status },
  })
}

export const RUBRIC_TYPES = [
  'DESCRIPTIVE',
  'ANALYTICAL',
  'COMPREHENSION',
  'ESSAY',
  'PRECIS',
] as const
export type RubricType = (typeof RUBRIC_TYPES)[number]
export const CAUTION_KINDS = ['NUMERIC_VARIANT', 'NEGATION'] as const
export type CautionKind = (typeof CAUTION_KINDS)[number]

export interface CautionRule {
  id: string
  kind: CautionKind
  phrase: string
}

export interface RubricConcept {
  id: string
  description: string
  aliases: string[]
  weight: number
  resource_ids: string[]
  caution_rules: CautionRule[]
}

export interface HumanCriterion {
  id: string
  name: string
  max: number
  /** One text per score, keyed "0" to "max". */
  anchors: Record<string, string>
}

/** The editable fields. Mirrors backend/app/schemas/rubrics.py (M05). */
export interface RubricFields {
  title: string
  subject_id: string
  model_answer?: string | null
  concepts: RubricConcept[]
  human_criteria: HumanCriterion[]
  source_refs: string[]
}

export type RubricCreate = RubricFields & { question_type: RubricType }
export type RubricUpdate = Partial<RubricFields> & { expected_revision: number }

/** API-47. */
export interface RubricSummary {
  id: string
  rubric_id: string
  version: number
  question_type: RubricType
  title: string
  subject_id: string
  status: ContentStatus
  concept_count: number
  criterion_count: number
  updated_at: string | null
}

/** API-48. */
export interface RubricDetail extends RubricFields {
  id: string
  rubric_id: string
  version: number
  question_type: RubricType
  concepts_hash: string
  authorship: 'TEAM_WRITTEN'
  status: ContentStatus
  revision: number
  approved_by: string | null
  approved_at: string | null
}

export interface RubricFilters extends ListFilters {
  subject_id?: string
}

/** API-47. */
export function listRubrics(filters: RubricFilters, signal?: AbortSignal) {
  const search = query({ ...filters, page_size: PAGE_SIZE })
  return apiGet<Page<RubricSummary>>(`/admin/rubrics?${search}`, { signal })
}

/** API-48. */
export function getRubric(id: string, signal?: AbortSignal) {
  return apiGet<RubricDetail>(`/admin/rubrics/${encodeURIComponent(id)}`, { signal })
}

/** API-30. */
export function createRubric(body: RubricCreate) {
  return apiRequest<{ id: string; rubric_id: string; version: number }>('POST', '/admin/rubrics', {
    body,
  })
}

/** API-49: writes a new draft version, with a new id. */
export function reviseRubric(id: string, body: RubricUpdate) {
  return apiRequest<{ id: string; version: number }>(
    'PATCH',
    `/admin/rubrics/${encodeURIComponent(id)}`,
    { body },
  )
}

/** M06 API-31: a question template for the generate form. */
export interface QuestionTemplate {
  id: string
  version: number
  type: QuestionType
  label: string
  example: string
}

/** M06 API-31 response. `missing` lists what an admin still has to add before review. */
export interface QuestionDraft {
  id: string
  question_id: string
  version: number
  status: ContentStatus
  generator: string
  template_id: string
  prompt: string
  missing: string[]
}

export function listQuestionTemplates(signal?: AbortSignal) {
  return apiGet<QuestionTemplate[]>('/admin/questions/templates', { signal })
}

export function generateQuestionDraft(body: {
  topic_id: string
  template_id: string
  source_ids: string[]
}) {
  return apiRequest<QuestionDraft>('POST', '/admin/questions/generate', { body })
}

/** D38: the names behind the source pickers. */
export interface SourceName {
  id: string
  title: string
  publisher: string
}

export function listSources(signal?: AbortSignal) {
  return apiGet<SourceName[]>('/admin/sources', { signal })
}
