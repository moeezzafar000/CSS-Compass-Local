import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function lectureErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return 'This lecture is not available. It may have been withdrawn.'
  }
  if (error instanceof ApiError && error.status === 422) {
    return 'Those filters are not valid. Pick a subject from the tabs.'
  }
  return authErrorMessage(error)
}
