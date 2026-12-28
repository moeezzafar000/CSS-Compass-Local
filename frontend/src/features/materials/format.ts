import type { ResourceCard, ResourceType } from '@/api/materials'

export const TYPE_LABEL: Record<ResourceType, string> = {
  NOTE: 'Reading note',
  PAPER: 'Past paper',
  MODEL_ANSWER: 'Model answer',
  BOOK: 'Book',
  ARTICLE: 'Article',
  VIDEO: 'Lecture',
}

const SHORT_LABEL: Record<ResourceType, string> = {
  NOTE: 'Note',
  PAPER: 'Past paper',
  MODEL_ANSWER: 'Model answer',
  BOOK: 'Book',
  ARTICLE: 'Article',
  VIDEO: 'Lecture',
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'Asia/Karachi',
  })
}

/** "Past paper · 2024 · Official examination body": the line under a title. */
export function metaLine(card: ResourceCard, subjectName?: string): string {
  return [
    SHORT_LABEL[card.type],
    card.author,
    card.year ? String(card.year) : null,
    subjectName,
    card.source?.publisher,
  ]
    .filter(Boolean)
    .join(' · ')
}

/** Where a card opens. Lectures and articles live in their own screens. */
export function cardLink(card: ResourceCard): string {
  return card.type === 'VIDEO' ? `/lectures/${card.id}` : `/study/materials/${card.id}`
}

export function subjectNameMap(subjects: { id: string; name: string }[] | undefined) {
  return new Map((subjects ?? []).map((subject) => [subject.id, subject.name]))
}
