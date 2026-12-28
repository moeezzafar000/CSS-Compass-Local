import { ApiError } from '@/api/client'
import { QUESTION_TYPES } from '@/api/admin'
import { authErrorMessage } from '@/features/auth/errors'

const ISSUES: Record<string, string> = {
  required: 'This field is required.',
  missing: 'This field is required.',
  file_or_body_required: 'Add a PDF or some body text.',
  unknown_file: 'The uploaded file was not found. Upload it again.',
  not_allowed_for_type: 'This field is not allowed for this type.',
  no_changes: 'Nothing has changed.',
  string_too_short: 'This value is too short.',
  string_too_long: 'This value is too long.',
  string_pattern_mismatch: 'This value is not in the expected format.',
  unknown_subject: 'That subject does not exist.',
  subject_not_in_pilot: 'Concept rubrics are only for Pakistan Affairs and Current Affairs.',
  url_parsing: 'Enter a valid web address.',
}

/** Plain names for fields whose raw name means little to an admin (shown in the message). */
const FIELD_LABELS: Record<string, string> = {
  rubric_version_id: 'Marking guide (rubric)',
}

/** One sentence for a field and issue that deserves more than "This field is required." */
const SPECIFIC: Record<string, string> = {
  'rubric_version_id:required':
    'Marking guide (rubric): attach an approved rubric to this draft before you submit it.',
}

function issueMessage(path: string, issue: string): string {
  const field = fieldPath(path)
  const specific = SPECIFIC[`${field}:${issue}`]
  if (specific) return specific
  return `${FIELD_LABELS[field] ?? field}: ${ISSUES[issue] ?? 'This value is not valid.'}`
}

/** "MCQ.key.option_id" (question bodies are a tagged union) becomes "key.option_id". */
function fieldPath(path: string): string {
  const parts = path.split('.')
  if ((QUESTION_TYPES as readonly string[]).includes(parts[0])) parts.shift()
  return parts.join('.')
}

/** 422 issues keyed by the top-level field, for showing next to inputs. */
export function adminFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.status !== 422) return {}
  const result: Record<string, string> = {}
  for (const field of error.fields) {
    const key = fieldPath(field.path).split('.')[0]
    if (key && !result[key]) result[key] = ISSUES[field.issue] ?? 'This value is not valid.'
  }
  return result
}

/** A sentence to show above an admin screen for an API failure. */
export function adminErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return authErrorMessage(error)
  switch (error.code) {
    case 'UNAUTHENTICATED':
      return 'Your session has ended. Sign in again.'
    case 'FORBIDDEN':
      return 'You do not have permission to do this.'
    case 'NOT_FOUND':
      return 'This item was not found. It may have been removed.'
    case 'REVISION_CONFLICT':
    case 'INVALID_TRANSITION':
      return `${error.message} Reload to see the latest version.`
    case 'CONFLICT':
    case 'LIMIT_EXCEEDED':
    case 'UNSUPPORTED_TYPE':
      return error.message
    case 'VALIDATION_FAILED': {
      const details = error.fields.map((f) => issueMessage(f.path, f.issue))
      return details.length
        ? `Some fields need attention. ${details.join(' ')}`
        : 'Some fields need attention.'
    }
  }
  return authErrorMessage(error)
}

export function isConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409
}
