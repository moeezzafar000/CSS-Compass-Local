import type { RecordedResource } from '@/api/recommendations'

/** A saved time, in the student's own clock. */
export function when(iso: string): string {
  return new Date(iso).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** What to say about a stored resource: never a title or a link for a withdrawn one. */
export function resourceNote(resource: RecordedResource): string | null {
  if (!resource.available) return 'No longer available'
  if (resource.changed) return 'Edited since this was suggested'
  return null
}
