/** M01 FR-004 `GET /me/subject-progress`. Mirrors backend/app/schemas/subject_progress.py. */
import { apiGet } from './client'

export interface SubjectProgressRow {
  subject_id: string
  subject_name: string
  questions_attempted: number
  questions_available: number
  resources_opened: number
  resources_available: number
}

export function getSubjectProgress(signal?: AbortSignal) {
  return apiGet<{ items: SubjectProgressRow[] }>('/me/subject-progress', { signal }).then(
    (body) => body.items,
  )
}
