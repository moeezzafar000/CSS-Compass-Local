import type { PaperLayout, PaperSection } from '@/api/mockPapers'

/** Where each question sits in a mock paper, and its paper number. */
export interface PaperIndex {
  sectionOf: Record<string, PaperSection>
  numberOf: Record<string, string>
  /** The part with its own time (Part I), if any. */
  timed: PaperSection | null
}

export function indexPaper(layout: PaperLayout): PaperIndex {
  const sectionOf: Record<string, PaperSection> = {}
  const numberOf: Record<string, string> = {}
  for (const section of layout.sections) {
    section.question_ids.forEach((id, i) => {
      sectionOf[id] = section
      numberOf[id] = section.numbers[i] ?? String(i + 1)
    })
  }
  return { sectionOf, numberOf, timed: layout.sections.find((s) => s.closes_at) ?? null }
}

/** Seconds from the server's clock to `iso`, never from the browser clock. */
export function secondsUntil(iso: string | null, serverTime: string): number | null {
  if (!iso) return null
  return Math.max(0, Math.round((Date.parse(iso) - Date.parse(serverTime)) / 1000))
}

/** "1 (iv)" -> "iv" for the palette; "5" stays "5". */
export function shortNumber(number: string): string {
  return /\((.+)\)/.exec(number)?.[1] ?? number
}

/**
 * Why the current question cannot be answered now, or null. The server enforces the same
 * rules (409 SECTION_CLOSED, SECTION_NOT_OPEN, CHOICE_LIMIT); this only explains them early.
 */
export function lockReason(
  section: PaperSection | undefined,
  index: PaperIndex,
  timedClosed: boolean,
  answeredHere: boolean,
  answeredInSection: number,
): string | null {
  if (!section) return null
  if (section === index.timed && timedClosed)
    return `${section.title} has been collected. Its answers can no longer change.`
  if (section.opens_after && index.timed?.key === section.opens_after && !timedClosed)
    return `${section.title} opens once you hand in ${index.timed.title} or its time ends.`
  if (!section.compulsory && !answeredHere && answeredInSection >= section.attempt)
    return `You have answered ${section.attempt} questions in ${section.title}. Clear one of them to answer this one instead.`
  return null
}

/** 180 -> "3 hours", 121 -> "2 hours 1 min", 8 -> "8 minutes". */
export function formatMinutes(minutes: number): string {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  if (h === 0) return `${m} minutes`
  const hours = `${h} ${h === 1 ? 'hour' : 'hours'}`
  return m === 0 ? hours : `${hours} ${m} min`
}
