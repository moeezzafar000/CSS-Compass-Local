import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function analyticsErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 422) {
    return 'Check the filters: the start date must not be after the end date, and the range may be at most 366 days.'
  }
  return authErrorMessage(error)
}
