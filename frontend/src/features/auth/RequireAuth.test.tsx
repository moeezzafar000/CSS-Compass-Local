import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

describe('RequireAuth and HomePage', () => {
  it('redirects to /login when there is no session (401)', async () => {
    mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/study')

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('shows a message for 403 ACCOUNT_INACTIVE', async () => {
    mockApi({ 'GET /me': () => apiError(403, 'ACCOUNT_INACTIVE') })
    renderApp('/')

    expect(await screen.findByRole('heading', { name: 'Account not active' })).toBeInTheDocument()
  })

  it('shows the user name and logs out with the CSRF token', async () => {
    setCsrfToken('csrf-9')
    const fetchMock = mockApi({
      'GET /me': () => json(ME),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    renderApp('/')

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Log out' }))

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    const logoutCall = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/logout')!
    expect(logoutCall[1]!.headers).toHaveProperty('X-CSRF-Token', 'csrf-9')
  })

  it('still signs out locally when the server rejects logout', async () => {
    mockApi({
      'GET /me': () => json(ME),
      'POST /auth/logout': () => apiError(403, 'CSRF_FAILED'),
    })
    renderApp('/')

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Log out' }))

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})
