import { describe, expect, it } from 'vitest'
import { ApiError } from '@/api/client'
import { adminErrorMessage } from './errors'

function invalid(path: string, issue: string): ApiError {
  return new ApiError(422, 'Validation failed', {
    code: 'VALIDATION_FAILED',
    fields: [{ path, issue }],
  })
}

describe('adminErrorMessage', () => {
  it('explains a draft submitted without a rubric in plain words, not the raw field name', () => {
    const message = adminErrorMessage(invalid('rubric_version_id', 'required'))
    expect(message).toContain('attach an approved rubric')
    expect(message).not.toContain('rubric_version_id')
  })

  it('still names other fields and their issue', () => {
    expect(adminErrorMessage(invalid('prompt', 'required'))).toBe(
      'Some fields need attention. prompt: This field is required.',
    )
  })

  it('keeps the field-name prefix for a question body path', () => {
    expect(adminErrorMessage(invalid('MCQ.key.option_id', 'missing'))).toContain(
      'key.option_id: This field is required.',
    )
  })
})
