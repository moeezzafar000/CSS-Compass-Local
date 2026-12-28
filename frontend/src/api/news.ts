/** M07 current affairs. Types mirror backend/app/schemas/news.py. */
import type { ContentStatus, Page } from './admin'
import { apiGet, apiRequest } from './client'

export const CATEGORIES = [
  'PAKISTAN',
  'INTERNATIONAL',
  'ECONOMY',
  'ENVIRONMENT',
  'SCIENCE_TECH',
  'GOVERNANCE',
] as const
export type Category = (typeof CATEGORIES)[number]

export const CATEGORY_LABELS: Record<Category, string> = {
  PAKISTAN: 'Pakistan',
  INTERNATIONAL: 'International',
  ECONOMY: 'Economy',
  ENVIRONMENT: 'Environment',
  SCIENCE_TECH: 'Science and technology',
  GOVERNANCE: 'Governance',
}

/** A CSS subject an item belongs to, worked out from its categories. */
export interface SubjectLink {
  id: string
  code: string
  name: string
}

/** API-23 item. `text` is the admin summary or, failing that, the feed excerpt. */
export interface Article {
  id: string
  title: string
  text: string
  text_kind: 'SUMMARY' | 'EXCERPT'
  categories: Category[]
  subjects?: SubjectLink[]
  source_name: string
  source_url: string
  published_at: string
  reviewed_at: string | null
}

/** An older item with the same normalised headline. Both stay separate entries (FR-037). */
export interface SameTitle {
  id: string
  title: string
  source_name: string
  status: ContentStatus
}

/** What the trained classifier said about an imported item. A suggestion only. */
export interface ClassifierNote {
  version: string
  label: Category | 'NOT_RELEVANT'
  confidence: number
}

export interface AdminArticle {
  id: string
  title: string
  permitted_excerpt: string | null
  summary: string | null
  categories: Category[]
  matched_terms: string[]
  score: number
  review_flag: 'AMBIGUOUS' | 'WEAK' | 'DUPLICATE_TITLE' | 'LOW_CONFIDENCE' | 'NOT_RELEVANT' | null
  classifier?: ClassifierNote | null
  same_title_as?: SameTitle | null
  origin: 'RSS' | 'MANUAL'
  source_name: string
  source_url: string
  published_at: string
  status: ContentStatus
  revision: number
}

export interface ArticleState {
  id: string
  status: ContentStatus
  revision: number
}

export interface ArticleCreate {
  title: string
  summary: string
  source_name: string
  source_url: string
  published_at: string
  categories: Category[]
}

export interface ArticleUpdate {
  expected_revision: number
  categories?: Category[]
  summary?: string
}

export interface FeedSource {
  configured: boolean
  source_id: string | null
  name: string | null
  last_success_at: string | null
  last_job_id: string | null
}

export interface JobStatus {
  id: string
  source_id: string
  state: 'QUEUED' | 'RUNNING' | 'DONE' | 'FAILED'
  fetched: number
  kept: number
  duplicates: number
  rejected: number
  held: number
  last_error: string | null
  updated_at: string
  finished_at: string | null
  last_success_at: string | null
}

function search(values: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) {
    if (value !== undefined && value !== '') params.set(name, String(value))
  }
  return params.toString()
}

export const NEWS_PAGE_SIZE = 10

/** API-23. */
export function getArticles(filters: { category?: string; page?: number }, signal?: AbortSignal) {
  const text = search({ ...filters, page_size: NEWS_PAGE_SIZE })
  return apiGet<Page<Article>>(`/current-affairs?${text}`, { signal })
}

export function listAdminArticles(
  filters: { status?: string; category?: string; page?: number },
  signal?: AbortSignal,
) {
  const text = search({ ...filters, page_size: NEWS_PAGE_SIZE })
  return apiGet<Page<AdminArticle>>(`/admin/current-affairs?${text}`, { signal })
}

export function getFeedSource(signal?: AbortSignal) {
  return apiGet<FeedSource>('/admin/current-affairs/source', { signal })
}

/** API-33. */
export function queueImport() {
  return apiRequest<{ job_id: string }>('POST', '/admin/current-affairs/sync', { body: {} })
}

/** API-34. */
export function getJob(id: string, signal?: AbortSignal) {
  return apiGet<JobStatus>(`/admin/jobs/${encodeURIComponent(id)}`, { signal })
}

export function createArticle(body: ArticleCreate) {
  return apiRequest<ArticleState>('POST', '/admin/current-affairs', { body })
}

export function updateArticle(id: string, body: ArticleUpdate) {
  return apiRequest<ArticleState>('PATCH', `/admin/current-affairs/${encodeURIComponent(id)}`, {
    body,
  })
}
