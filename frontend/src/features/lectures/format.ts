import type { Lecture } from '@/api/lectures'

export function minutes(value: number | null): string | null {
  return value === null ? null : `${value} min`
}

/** "English Essay · 24 min": the details line under a lecture title. */
export function detailLine(lecture: Lecture): string {
  return [lecture.subject_name, minutes(lecture.duration_min)].filter(Boolean).join(' · ')
}

/**
 * The embed address for the player. The id comes from the server, which only sets it for a
 * YouTube video link, and the privacy-enhanced host sets no cookies until the student plays.
 */
export function embedUrl(videoId: string): string {
  return `https://www.youtube-nocookie.com/embed/${encodeURIComponent(videoId)}?rel=0`
}

export function watchUrl(videoId: string): string {
  return `https://www.youtube.com/watch?v=${encodeURIComponent(videoId)}`
}
