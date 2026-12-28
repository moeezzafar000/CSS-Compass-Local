import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function practiceErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'ATTEMPT_ACTIVE':
        return error.message
      case 'REVISION_CONFLICT':
        return 'This attempt was changed in another tab. Reload this page to continue.'
      case 'ATTEMPT_CLOSED':
        return 'This attempt has closed, so the answer was not saved.'
      case 'LIMIT_EXCEEDED':
      case 'SECTION_CLOSED':
      case 'SECTION_NOT_OPEN':
      case 'CHOICE_LIMIT':
        return error.message
    }
    if (error.status === 404) return 'This attempt was not found.'
    if (error.status === 422) {
      const reason = error.fields.map((f) => f.issue).join(' ')
      if (reason.includes('no_published_questions'))
        return 'No published questions match this choice yet. Try another subject or topic.'
      if (reason.includes('string_too_long'))
        return 'This answer is too long to save, even though it is within the word limit. Shorten it.'
      if (reason.includes('blank_submission'))
        return 'Answer at least one question before you submit.'
      if (reason.includes('question_unavailable'))
        return 'One of those questions is no longer available.'
      return 'Those choices are not valid. Check them and try again.'
    }
  }
  return authErrorMessage(error)
}
