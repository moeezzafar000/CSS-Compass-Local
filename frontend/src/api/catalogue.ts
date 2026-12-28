/** M10 catalogue admin (FR-053, D54). Types mirror backend/app/schemas/catalogue.py. */
import { apiGet, apiRequest } from './client'

export type SourceKind = 'OFFICIAL_PAPER' | 'BOOK' | 'TEAM_AUTHORED' | 'NEWS' | 'VIDEO'

export interface CatalogueSource {
  id: string
  publisher: string
  title: string
  source_kind: SourceKind | null
  access_date: string | null
  permission_basis: string | null
  url: string | null
}

export interface SubjectInput {
  code: string
  name: string
  group: 'COMPULSORY' | 'OPTIONAL'
  display_order: number
}

export interface TopicInput {
  subject_id: string
  code: string
  name: string
  display_order: number
  parent_id?: string | null
}

export interface SourceInput {
  publisher: string
  title: string
  source_kind: SourceKind
  access_date: string
  permission_basis: string
  url?: string | null
}

const BASE = '/admin/catalogue'

export function createSubject(body: SubjectInput) {
  return apiRequest<{ id: string }>('POST', `${BASE}/subjects`, { body })
}

export function renameSubject(id: string, name: string) {
  return apiRequest<void>('PATCH', `${BASE}/subjects/${encodeURIComponent(id)}`, { body: { name } })
}

export function createTopic(body: TopicInput) {
  return apiRequest<{ id: string }>('POST', `${BASE}/topics`, { body })
}

export function renameTopic(id: string, name: string) {
  return apiRequest<void>('PATCH', `${BASE}/topics/${encodeURIComponent(id)}`, { body: { name } })
}

export function listCatalogueSources(signal?: AbortSignal) {
  return apiGet<CatalogueSource[]>(`${BASE}/sources`, { signal })
}

export function createSource(body: SourceInput) {
  return apiRequest<{ id: string }>('POST', `${BASE}/sources`, { body })
}

export function renameSource(id: string, title: string) {
  return apiRequest<void>('PATCH', `${BASE}/sources/${encodeURIComponent(id)}`, { body: { title } })
}
