/** M03 past-paper writing practice (D60). Types mirror backend/app/schemas/writing_practice.py. */
import type { Page } from './admin'
import { apiGet } from './client'

export interface WritingPracticeItem {
  question_id: string
  subject_id: string
  prompt: string
  /** "Based on Pakistan Affairs 2016, Q2": never the paper's own wording. */
  label: string
  year: number
  question_no: number
  paper_url: string
  paper_kind: 'FPSC' | 'THIRD_PARTY'
  word_limit: number | null
  /** Says plainly that the wording is the project's and that nothing is marked. */
  notice: string
}

/** GET /practice/writing. */
export function listWritingPractice(
  params: { subject_id?: string; page: number; page_size: number },
  signal?: AbortSignal,
) {
  const search = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.page_size),
  })
  if (params.subject_id) search.set('subject_id', params.subject_id)
  return apiGet<Page<WritingPracticeItem>>(`/practice/writing?${search}`, { signal })
}
