import { ApiError } from '@/api/client'
import { authErrorMessage } from '@/features/auth/errors'

export function materialErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return 'This item is not available. It may have been withdrawn.'
  }
  if (error instanceof ApiError && error.status === 403) {
    return 'This file is not cleared for download.'
  }
  if (error instanceof ApiError && error.status === 422) {
    return 'Those filters are not valid. Reset them and try again.'
  }
  return authErrorMessage(error)
}
