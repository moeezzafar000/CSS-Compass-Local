import type { PracticeHint, RankedResource } from '@/api/recommendations'

/** The practice setup page, pre-filled with the subject and the topic (FR-022). */
export function practiceLink(hint: PracticeHint): string {
  const params = new URLSearchParams({ subject: hint.subject_id })
  for (const topic of hint.topic_ids) params.append('topic', topic)
  return `/practice?${params.toString()}`
}

/** Where a suggested resource opens: lectures have their own screen. */
export function resourceLink(resource: Pick<RankedResource, 'id' | 'type'>): string {
  return resource.type === 'VIDEO' ? `/lectures/${resource.id}` : `/study/materials/${resource.id}`
}
