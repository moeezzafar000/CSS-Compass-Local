import { apiGet, apiRequest } from './client'

export type Review = {
  id: string
  question_id?: string
  created_at: string
  state: 'WAITING' | 'ASSIGNED' | 'RELEASED'
  revision: number
  kind: string
  criteria?: string[]
  version?: number
  rubric_version?: number | null
  answer?: string
  accepted?: string[] | null
  prompt?: string
  history?: {
    at: string
    action: string
    criterion?: string
    quote?: string
    feedback?: string
    next_step?: string
    reason?: string
    revision_text?: string
  }[]
}
export const reviewQueue = () => apiGet<Review[]>('/answer-reviews')
export const personalReviews = (id: string) => apiGet<Review[]>('/attempts/' + id + '/reviews')
export const askReviewer = (attempt: string, question: string) =>
  apiRequest<Review>('POST', '/attempts/' + attempt + '/reviews/' + question)
export const updateReview = (
  r: Review,
  action: 'claim' | 'release' | 'appeal',
  fields: Record<string, string> = {},
) =>
  apiRequest<Review>('POST', '/answer-reviews/' + r.id + '/' + action, {
    body: { ...fields, revision: r.revision },
  })
