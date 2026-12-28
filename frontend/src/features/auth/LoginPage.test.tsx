import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { getCsrfToken, setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

async function fillAndSubmit(email = 'sara@example.test', password = 'correct horse battery') {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Email'), email)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('LoginPage', () => {
  it('signs in, keeps the CSRF token and shows the home page', async () => {
    const fetchMock = mockApi({
      'GET /me': [() => apiError(401, 'UNAUTHENTICATED'), () => json(ME)],
      'POST /auth/login': () =>
        json({ user: ME, csrf_token: 'csrf-1', expires_at: '2026-12-05T20:00:00Z' }),
    })
    renderApp('/login')

    await fillAndSubmit()

    expect(await screen.findByText('Welcome, Sara Khan')).toBeInTheDocument()
    expect(getCsrfToken()).toBe('csrf-1')
    const loginCall = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/login')!
    expect(JSON.parse(loginCall[1]!.body as string)).toEqual({
      email: 'sara@example.test',
      password: 'correct horse battery',
    })
  })

  it('shows a generic message for 401 INVALID_CREDENTIALS', async () => {
    mockApi({
      'GET /me': () => apiError(401, 'UNAUTHENTICATED'),
      'POST /auth/login': () => apiError(401, 'INVALID_CREDENTIALS'),
    })
    renderApp('/login')

    await fillAndSubmit()

    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
    expect(screen.getByLabelText('Password')).toHaveValue('')
  })

  it('shows the wait time for 429 RATE_LIMITED', async () => {
    mockApi({
      'GET /me': () => apiError(401, 'UNAUTHENTICATED'),
      'POST /auth/login': () =>
        apiError(429, 'RATE_LIMITED', 'Too many', { headers: { 'Retry-After': '600' } }),
    })
    renderApp('/login')

    await fillAndSubmit()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many attempts. Try again in 10 minutes.',
    )
  })

  it('validates before calling the API', async () => {
    const fetchMock = mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/login')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1) // only GET /me
  })
})
