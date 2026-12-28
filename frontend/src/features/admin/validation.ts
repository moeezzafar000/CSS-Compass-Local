/** Client-side checks that mirror the backend schemas. The server stays the authority. */
import type { QuestionType } from '@/api/admin'

export const TITLE_MAX = 200
export const BODY_MAX = 200_000
export const PROMPT_MAX = 20_000
export const PDF_MAX_BYTES = 10 * 1024 * 1024
export const WORD_CAPS: Partial<Record<QuestionType, number>> = { ESSAY: 3000, PRECIS: 500 }

const OBJECT_ID = /^[0-9a-fA-F]{24}$/

export type Errors = Record<string, string>

export function parseList(value: string, separator: RegExp = /[\s,]+/): string[] {
  return value
    .split(separator)
    .map((item) => item.trim())
    .filter(Boolean)
}

export function checkId(
  errors: Errors,
  field: string,
  value: string,
  message = 'Choose one from the list.',
): void {
  if (!OBJECT_ID.test(value.trim())) errors[field] = message
}

export function checkTopics(errors: Errors, value: string): void {
  const topics = parseList(value)
  if (topics.length === 0) errors.topic_ids = 'Choose at least one topic.'
  else if (topics.length > 20) errors.topic_ids = 'At most 20 topics.'
  else if (!topics.every((id) => OBJECT_ID.test(id)))
    errors.topic_ids = 'Choose topics from the list.'
  else if (new Set(topics.map((id) => id.toLowerCase())).size !== topics.length)
    errors.topic_ids = 'Topics must not repeat.'
}

export function checkUrl(errors: Errors, field: string, value: string): void {
  if (!value.trim()) return
  try {
    const url = new URL(value.trim())
    if (url.protocol === 'http:' || url.protocol === 'https:') return
  } catch {
    // fall through to the message
  }
  errors[field] = 'Enter a web address starting with http:// or https://.'
}

export function checkPdf(file: File): string | undefined {
  if (!file.name.toLowerCase().endsWith('.pdf')) return 'Only PDF files are accepted.'
  if (file.size > PDF_MAX_BYTES) return 'The PDF must be 10 MiB or smaller.'
  return undefined
}
