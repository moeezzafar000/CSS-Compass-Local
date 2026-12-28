import { screen } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { getCsrfToken, setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { validateChangePassword } from './validation'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const CURRENT = 'old-password-123'
const NEW = 'new-password-456'

async function submit(user: UserEvent, confirm = NEW) {
  await user.type(await screen.findByLabelText('Current password'), CURRENT)
  await user.type(screen.getByLabelText('New password'), NEW)
  await user.type(screen.getByLabelText('Confirm new password'), confirm)
  await user.click(screen.getByRole('button', { name: 'Change password' }))
}

const SESSION = { user: ME, csrf_token: 'csrf-2', expires_at: '2026-12-07T22:00:00Z' }

describe('validateChangePassword', () => {
  it('checks every field', () => {
    expect(
      validateChangePassword({ currentPassword: '', newPassword: 'short', confirmPassword: 'x' }),
    ).toEqual({
      currentPassword: 'Enter your current password.',
      newPassword: 'Password must be at least 12 characters.',
      confirmPassword: 'Passwords do not match.',
    })
    expect(
      validateChangePassword({
        currentPassword: CURRENT,
        newPassword: CURRENT,
        confirmPassword: CURRENT,
      }).newPassword,
    ).toBe('Choose a password that differs from your current one.')
    expect(
      validateChangePassword({ currentPassword: CURRENT, newPassword: NEW, confirmPassword: NEW }),
    ).toEqual({})
  })
})

describe('ChangePasswordPage', () => {
  it('does not call the server when the confirmation differs', async () => {
    const fetchMock = mockApi({ 'GET /me': () => json(ME) })
    renderApp('/account/password')

    await submit(userEvent.setup(), 'something-else-1')

    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('changes the password and keeps the new CSRF token', async () => {
    setCsrfToken('csrf-1')
    const fetchMock = mockApi({
      'GET /me': () => json(ME),
      'POST /me/password': () => json(SESSION),
    })
    renderApp('/account/password')

    await submit(userEvent.setup())

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Password changed. Other devices have been signed out.',
    )
    expect(getCsrfToken()).toBe('csrf-2')
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'POST')!
    expect(JSON.parse(init!.body as string)).toEqual({
      current_password: CURRENT,
      new_password: NEW,
    })
    expect(screen.getByLabelText('New password')).toHaveValue('')
  })

  it('says when the current password is wrong', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'POST /me/password': () => apiError(403, 'CURRENT_PASSWORD_INCORRECT', 'wrong'),
    })
    renderApp('/account/password')

    await submit(userEvent.setup())

    expect(await screen.findByRole('alert')).toHaveTextContent('Current password is incorrect.')
    expect(screen.getByLabelText('Current password')).toHaveValue('')
    expect(getCsrfToken()).toBe('csrf-1')
  })

  it('shows the wait time when rate limited', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'POST /me/password': () =>
        apiError(429, 'RATE_LIMITED', 'slow', { headers: { 'Retry-After': '120' } }),
    })
    renderApp('/account/password')

    await submit(userEvent.setup())

    expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 2 minutes.')
  })
})

describe('ProfilePage', () => {
  it('links to the change password page', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/account')

    expect(await screen.findByRole('link', { name: 'Change password' })).toHaveAttribute(
      'href',
      '/account/password',
    )
  })
})
