import { ApiError } from '@/api/client'

export function formatRetryAfter(seconds: number | null): string {
  if (seconds === null) return 'Try again later.'
  if (seconds < 60) return `Try again in ${seconds} second${seconds === 1 ? '' : 's'}.`
  const minutes = Math.ceil(seconds / 60)
  return `Try again in ${minutes} minute${minutes === 1 ? '' : 's'}.`
}

const FIELD_ISSUES: Record<string, string> = {
  string_too_short: 'This value is too short.',
  string_too_long: 'This value is too long.',
  missing: 'This field is required.',
  value_error: 'This value is not valid.',
}

/** Map a 422 VALIDATION_FAILED body to per-field messages, keyed by the top-level field. */
export function fieldErrorsFrom(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.status !== 422) return {}
  const result: Record<string, string> = {}
  for (const field of error.fields) {
    const key = field.path.split('.')[0]
    if (key && !result[key]) result[key] = FIELD_ISSUES[field.issue] ?? 'This value is not valid.'
  }
  return result
}

/** A sentence to show above an auth form for an API failure. */
export function authErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Could not reach the server. Check your connection.'
  switch (error.code) {
    case 'CURRENT_PASSWORD_INCORRECT':
      return 'Current password is incorrect.'
    case 'INVALID_CREDENTIALS':
      return 'Email or password is incorrect.'
    case 'EMAIL_TAKEN':
      return 'An account with this email already exists. Sign in instead.'
    case 'RATE_LIMITED':
      return `Too many attempts. ${formatRetryAfter(error.retryAfter)}`
    case 'ACCOUNT_INACTIVE':
      return 'This account is not active. Contact an administrator.'
    case 'VALIDATION_FAILED':
      return 'Some fields need attention.'
    case 'CSRF_FAILED':
      return 'Your request was blocked for security. Reload the page and try again.'
  }
  if (error.status === 429) return `Too many attempts. ${formatRetryAfter(error.retryAfter)}`
  if (error.status === 503 || error.status >= 500)
    return 'The server is unavailable right now. Try again shortly.'
  return error.message
}
