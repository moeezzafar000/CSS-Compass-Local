import { screen } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

async function submit(user: UserEvent) {
  await user.type(await screen.findByLabelText('Password'), 'a-test-password')
  await user.type(screen.getByLabelText('Type DELETE to confirm'), 'DELETE')
  await user.click(screen.getByRole('button', { name: 'Delete my account' }))
}

describe('DeleteAccountPage', () => {
  it('promises deletion within seven days and says what is deleted', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/account/delete')

    const page = await screen.findByRole('heading', { name: 'Delete your account' })
    const text = page.parentElement!.textContent!
    expect(text).toMatch(/within 7 days we permanently delete/i)
    expect(text).not.toMatch(/deleted within 30 days/)
    expect(text).toMatch(/backup is ever restored, your deletion is applied again/)
    expect(text).toMatch(/answers, attempts, marks and feedback, bookmarks/)
  })

  it('requires the password and the word DELETE', async () => {
    const fetchMock = mockApi({ 'GET /me': () => json(ME) })
    renderApp('/account/delete')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Type DELETE to confirm'), 'delete')
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))

    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(screen.getByText('Type DELETE in capital letters.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('requests deletion, signs out and says when it is due', async () => {
    setCsrfToken('csrf-1')
    const fetchMock = mockApi({
      'GET /me': () => json(ME),
      'DELETE /me': () =>
        json(
          { deletion_request_id: 'd1', state: 'REQUESTED', complete_by: '2027-01-04T12:00:00Z' },
          202,
        ),
    })
    renderApp('/account/delete')

    await submit(userEvent.setup())

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('deletion is due by 4 January 2027')
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'DELETE')!
    expect(JSON.parse(init!.body as string)).toEqual({
      password: 'a-test-password',
      confirm: 'DELETE',
    })
  })

  it('offers to sign in again on RECENT_LOGIN_REQUIRED', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'DELETE /me': () => apiError(403, 'RECENT_LOGIN_REQUIRED', 'Sign in again to continue.'),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    renderApp('/account/delete')
    const user = userEvent.setup()

    await submit(user)
    expect(await screen.findByRole('alert')).toHaveTextContent('Sign in again to continue.')
    expect(screen.getByLabelText('Password')).toHaveValue('')

    await user.click(screen.getByRole('button', { name: 'Sign in again' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('explains a rate limit', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'DELETE /me': () =>
        apiError(429, 'RATE_LIMITED', 'slow', { headers: { 'Retry-After': '120' } }),
    })
    renderApp('/account/delete')

    await submit(userEvent.setup())

    expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 2 minutes.')
  })
})
