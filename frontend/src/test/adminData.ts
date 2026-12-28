/** Synthetic fixtures for the admin screen tests. */
import { ME } from './renderApp'

export const ADMIN = { ...ME, name: 'Ada Admin', role: 'ADMIN' }
export const SUBJECT = 'a'.repeat(24)
export const TOPIC = 'b'.repeat(24)
export const SOURCE = 'c'.repeat(24)

export function page<T>(items: T[], total = items.length, number = 1) {
  return { items, page: number, page_size: 20, total }
}

export const MATERIAL = {
  id: 'm1',
  type: 'NOTE',
  title: 'Indus Waters notes',
  subject_id: SUBJECT,
  topic_ids: [TOPIC],
  source_id: SOURCE,
  year: 2024,
  has_file: false,
  status: 'DRAFT',
  revision: 3,
  updated_at: '2026-12-01T00:00:00Z',
}

export const MATERIAL_DETAIL = {
  ...MATERIAL,
  body_markdown: 'Saved body',
  video_url: null,
  canonical_url: 'https://example.com/source',
}

export const MCQ = {
  id: 'q1',
  question_id: 'qq',
  version: 1,
  type: 'MCQ',
  prompt: 'Which river is longest?',
  subject_id: SUBJECT,
  topic_ids: [TOPIC],
  source_id: SOURCE,
  options: [
    { id: 'A', text: 'Indus' },
    { id: 'B', text: 'Ravi' },
  ],
  key: { option_id: 'A' },
  rubric_version_id: null,
  max_mark: 1,
  word_limit: null,
  assessment_mode: 'OBJECTIVE',
  generated: false,
  status: 'DRAFT',
  revision: 1,
}
