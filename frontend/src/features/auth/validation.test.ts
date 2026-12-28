import { describe, expect, it } from 'vitest'

import { authErrorMessage, fieldErrorsFrom, formatRetryAfter } from './errors'
import { validateLogin, validateRegister } from './validation'
import { ApiError } from '@/api/client'

describe('validation', () => {
  it('flags an empty login form', () => {
    expect(validateLogin({ email: '', password: '' })).toEqual({
      email: 'Enter your email address.',
      password: 'Enter your password.',
    })
  })

  it('matches the backend register rules', () => {
    const errors = validateRegister({
      name: '   ',
      email: 'not-an-email',
      password: 'short',
      confirmPassword: 'different',
    })
    expect(Object.keys(errors).sort()).toEqual(['confirmPassword', 'email', 'name', 'password'])
    expect(errors.password).toMatch(/at least 12/)
    expect(
      validateRegister({
        name: 'Sara',
        email: 'sara@example.test',
        password: 'a'.repeat(12),
        confirmPassword: 'a'.repeat(12),
      }),
    ).toEqual({})
    expect(
      validateRegister({
        name: 'x'.repeat(81),
        email: 'sara@example.test',
        password: 'a'.repeat(129),
        confirmPassword: 'a'.repeat(129),
      }),
    ).toMatchObject({ name: expect.any(String), password: expect.any(String) })
  })
})

describe('error messages', () => {
  it('formats Retry-After', () => {
    expect(formatRetryAfter(1)).toBe('Try again in 1 second.')
    expect(formatRetryAfter(61)).toBe('Try again in 2 minutes.')
    expect(formatRetryAfter(null)).toBe('Try again later.')
  })

  it('maps 422 fields to the top-level field', () => {
    const error = new ApiError(422, 'bad', {
      code: 'VALIDATION_FAILED',
      fields: [{ path: 'email', issue: 'value_error' }],
    })
    expect(fieldErrorsFrom(error)).toEqual({ email: 'This value is not valid.' })
  })

  it('explains network failures', () => {
    expect(authErrorMessage(new TypeError('fetch failed'))).toMatch(/Could not reach/)
  })
})
