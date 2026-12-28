/**
 * Client-side checks that mirror backend/app/schemas/auth.py. The server stays the
 * authority: these only catch obvious mistakes before a round trip.
 */
export type FieldErrors<K extends string> = Partial<Record<K, string>>

export const PASSWORD_MIN = 12
export const PASSWORD_MAX = 128
export const NAME_MAX = 80
export const EMAIL_MAX = 254

// Loose on purpose: the backend's email-validator is the real check.
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateEmail(email: string): string | undefined {
  const value = email.trim()
  if (!value) return 'Enter your email address.'
  if (value.length > EMAIL_MAX) return `Email must be at most ${EMAIL_MAX} characters.`
  if (!EMAIL_PATTERN.test(value)) return 'Enter a valid email address.'
  return undefined
}

export function validateLogin(input: {
  email: string
  password: string
}): FieldErrors<'email' | 'password'> {
  const errors: FieldErrors<'email' | 'password'> = {}
  const email = validateEmail(input.email)
  if (email) errors.email = email
  if (!input.password) errors.password = 'Enter your password.'
  else if (input.password.length > PASSWORD_MAX)
    errors.password = `Password must be at most ${PASSWORD_MAX} characters.`
  return errors
}

export function validateRegister(input: {
  name: string
  email: string
  password: string
  confirmPassword: string
}): FieldErrors<'name' | 'email' | 'password' | 'confirmPassword'> {
  const errors: FieldErrors<'name' | 'email' | 'password' | 'confirmPassword'> = {}
  const name = input.name.trim()
  if (!name) errors.name = 'Enter your name.'
  else if (name.length > NAME_MAX) errors.name = `Name must be at most ${NAME_MAX} characters.`
  const email = validateEmail(input.email)
  if (email) errors.email = email
  if (input.password.length < PASSWORD_MIN)
    errors.password = `Password must be at least ${PASSWORD_MIN} characters.`
  else if (input.password.length > PASSWORD_MAX)
    errors.password = `Password must be at most ${PASSWORD_MAX} characters.`
  if (input.confirmPassword !== input.password) errors.confirmPassword = 'Passwords do not match.'
  return errors
}

type PasswordField = 'currentPassword' | 'newPassword' | 'confirmPassword'

/** Mirrors ChangePasswordRequest in backend/app/schemas/auth.py (API-55). */
export function validateChangePassword(input: {
  currentPassword: string
  newPassword: string
  confirmPassword: string
}): FieldErrors<PasswordField> {
  const errors: FieldErrors<PasswordField> = {}
  if (!input.currentPassword) errors.currentPassword = 'Enter your current password.'
  else if (input.currentPassword.length > PASSWORD_MAX)
    errors.currentPassword = `Password must be at most ${PASSWORD_MAX} characters.`
  if (input.newPassword.length < PASSWORD_MIN)
    errors.newPassword = `Password must be at least ${PASSWORD_MIN} characters.`
  else if (input.newPassword.length > PASSWORD_MAX)
    errors.newPassword = `Password must be at most ${PASSWORD_MAX} characters.`
  else if (input.newPassword === input.currentPassword)
    errors.newPassword = 'Choose a password that differs from your current one.'
  if (input.confirmPassword !== input.newPassword)
    errors.confirmPassword = 'Passwords do not match.'
  return errors
}

export const SUBJECT_MAX = 80
export const SUBJECTS_MAX = 20
export const EXAM_YEAR_MIN = 2000
export const EXAM_YEAR_MAX = 2100

/** Mirrors Name and Preferences in backend/app/schemas/user.py. */
export function validateProfile(input: {
  name: string
  examYear: string
}): FieldErrors<'name' | 'examYear'> {
  const errors: FieldErrors<'name' | 'examYear'> = {}
  const name = input.name.trim()
  if (!name) errors.name = 'Enter your name.'
  else if (name.length > NAME_MAX) errors.name = `Name must be at most ${NAME_MAX} characters.`
  const year = input.examYear.trim()
  if (year) {
    const value = Number(year)
    if (!/^\d{4}$/.test(year) || value < EXAM_YEAR_MIN || value > EXAM_YEAR_MAX)
      errors.examYear = `Enter a year from ${EXAM_YEAR_MIN} to ${EXAM_YEAR_MAX}, or leave it empty.`
  }
  return errors
}

/** Why `subject` cannot be added to the list, if it cannot. */
export function validateSubject(subject: string, existing: readonly string[]): string | undefined {
  const value = subject.trim()
  if (!value) return 'Enter a subject name.'
  if (value.length > SUBJECT_MAX) return `Subject must be at most ${SUBJECT_MAX} characters.`
  if (existing.some((item) => item.toLowerCase() === value.toLowerCase()))
    return 'That subject is already in your list.'
  if (existing.length >= SUBJECTS_MAX) return `You can list at most ${SUBJECTS_MAX} subjects.`
  return undefined
}
