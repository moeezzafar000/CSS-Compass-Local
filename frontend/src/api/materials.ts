/** M02 study material endpoints. Types mirror backend/app/schemas/study.py and resources.py. */
import { API_BASE, apiGet, apiRequest } from './client'

export type ResourceType = 'NOTE' | 'PAPER' | 'MODEL_ANSWER' | 'BOOK' | 'ARTICLE' | 'VIDEO'

export interface SourceRef {
  id: string
  publisher: string
  title: string
  url: string | null
  access_date: string
  source_kind: 'OFFICIAL_PAPER' | 'BOOK' | 'TEAM_AUTHORED' | 'NEWS' | 'VIDEO'
}

/** FR-062: one chapter of a book. `pages` is absent when not recorded. */
export interface Chapter {
  title: string
  pages?: string
}

/** The shared list shape (ResourceCard). Never carries the file key or the body. */
export interface ResourceCard {
  id: string
  type: ResourceType
  title: string
  subject_id: string
  topic_ids: string[]
  year: number | null
  /** Who wrote it, when recorded (FR-009, FR-060). Null means not recorded. */
  author?: string | null
  source: SourceRef | null
  has_file: boolean
  bookmarked: boolean
}

export interface MaterialDetail extends ResourceCard {
  body_markdown: string | null
  video_url: string | null
  local_pdf?: boolean
  canonical_url: string | null
  /** BOOK only (FR-062). Empty when none are recorded. */
  chapters?: Chapter[]
  /** False when the source is not cleared for download (API-11 would answer 403). */
  downloadable: boolean
  revision: number
  published_at: string | null
  subject_name: string | null
  topic_names: string[]
}

export interface Subject {
  id: string
  code: string
  name: string
  group: 'COMPULSORY' | 'OPTIONAL'
  syllabus_version: string
  available_content_count: number
  display_order: number
}

export interface Topic {
  id: string
  subject_id: string
  parent_id: string | null
  code: string
  name: string
  available_content_count: number
}

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export interface MaterialFilters {
  q?: string
  subject_id?: string
  topic_id?: string
  type?: ResourceType
  year?: number
  page?: number
  page_size?: number
}

function withQuery(path: string, params: object): string {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(name, String(value))
  }
  const text = search.toString()
  return text ? `${path}?${text}` : path
}

/** API-07. */
export function getSubjects(signal?: AbortSignal) {
  return apiGet<{ items: Subject[] }>('/subjects', { signal }).then((body) => body.items)
}

/** API-08. */
export function getTopics(subjectId: string, signal?: AbortSignal) {
  return apiGet<{ items: Topic[] }>(withQuery('/topics', { subject_id: subjectId }), {
    signal,
  }).then((body) => body.items)
}

/** API-09. */
export function searchMaterials(filters: MaterialFilters, signal?: AbortSignal) {
  return apiGet<Page<ResourceCard>>(withQuery('/materials', filters), { signal })
}

/** API-10. */
export function getMaterial(id: string, signal?: AbortSignal) {
  return apiGet<MaterialDetail>(`/materials/${encodeURIComponent(id)}`, { signal })
}

/** API-11 is a plain download: the browser sends the session cookie with this link. */
export function materialFileUrl(id: string): string {
  return `${API_BASE}/materials/${encodeURIComponent(id)}/file`
}

/** API-12. Repeating it is harmless. */
export function addBookmark(id: string) {
  return apiRequest<{ resource_id: string; bookmarked: true; created_at: string }>(
    'PUT',
    `/me/bookmarks/${encodeURIComponent(id)}`,
  )
}

/** API-13. */
export function removeBookmark(id: string) {
  return apiRequest<void>('DELETE', `/me/bookmarks/${encodeURIComponent(id)}`)
}

/** API-39. */
export function getBookmarks(page: number, pageSize: number, signal?: AbortSignal) {
  return apiGet<Page<ResourceCard>>(withQuery('/me/bookmarks', { page, page_size: pageSize }), {
    signal,
  })
}

export function localPaperUrl(id: string) {
  return API_BASE + '/materials/' + encodeURIComponent(id) + '/local-paper'
}
