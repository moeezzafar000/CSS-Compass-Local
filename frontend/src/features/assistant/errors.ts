import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function assistantErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) {
      const wait = error.retryAfter
        ? ` Try again in about ${Math.ceil(error.retryAfter / 60)} minutes.`
        : ''
      return `You have reached the limit of 20 questions an hour.${wait}`
    }
    if (error.status === 503) {
      return 'The assistant is unavailable right now. Your study material is still open in Study.'
    }
    if (error.status === 422) {
      if (error.fields.some((f) => f.path === 'topic_id')) return 'Choose a topic from the list.'
      if (error.fields.some((f) => f.path === 'draft_text')) {
        return 'Paste a draft of up to 600 words to get suggestions.'
      }
      return 'Check your question: it must have text and be at most 1,000 characters.'
    }
  }
  return authErrorMessage(error)
}
