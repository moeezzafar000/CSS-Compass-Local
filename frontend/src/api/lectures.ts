/** M13 lecture endpoints. Types mirror backend/app/schemas/lectures.py. */
import { apiGet } from './client'
import type { ResourceCard } from './materials'
import type { PracticeHint } from './recommendations'

export interface Lecture {
  id: string
  type: 'VIDEO'
  title: string
  subject_id: string
  topic_ids: string[]
  year: number | null
  has_file: boolean
  bookmarked: boolean
  /** The stored link. Show the player only when `youtube_video_id` is set. */
  video_url: string
  youtube_video_id: string | null
  channel: string | null
  duration_min: number | null
  subject_name: string | null
  topic_names: string[]
}

export interface LecturePage {
  items: Lecture[]
  page: number
  page_size: number
  total: number
}

export interface LectureFilters {
  subject_id?: string
  topic_id?: string
  page?: number
  page_size?: number
}

/** API-24. */
export function getLectures(filters: LectureFilters, signal?: AbortSignal) {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') search.set(name, String(value))
  }
  const text = search.toString()
  return apiGet<LecturePage>(text ? `/lectures?${text}` : '/lectures', { signal })
}

/** One published lecture, for the player screen. */
export function getLecture(id: string, signal?: AbortSignal) {
  return apiGet<Lecture>(`/lectures/${encodeURIComponent(id)}`, { signal })
}

/** FR-075: approved notes and practice that share the lecture's subject and topic tags. */
export interface LectureRelated {
  notes: ResourceCard[]
  practice: PracticeHint | null
  /** Published questions the practice link would draw from (0: none yet). */
  practice_questions: number
}

export function getLectureRelated(id: string, signal?: AbortSignal) {
  return apiGet<LectureRelated>(`/lectures/${encodeURIComponent(id)}/related`, { signal })
}
