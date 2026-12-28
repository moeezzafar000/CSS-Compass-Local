import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function newsErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 422) {
    return 'That filter is not valid. Pick a category from the tabs.'
  }
  return authErrorMessage(error)
}
