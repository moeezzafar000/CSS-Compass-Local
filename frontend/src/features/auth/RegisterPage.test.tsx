import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

async function fillForm(password = 'a long passphrase', confirm = password) {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Full name'), 'Sara Khan')
  await user.type(screen.getByLabelText('Email'), 'sara@example.test')
  await user.type(screen.getByLabelText('Password'), password)
  await user.type(screen.getByLabelText('Confirm password'), confirm)
  await user.click(screen.getByRole('button', { name: 'Create account' }))
}

const loggedIn = () => json({ user: ME, csrf_token: 'c', expires_at: '2026-12-05T20:00:00Z' })

describe('RegisterPage', () => {
  it('creates the account, signs in and opens the home page', async () => {
    const fetchMock = mockApi({
      'GET /me': [() => apiError(401, 'UNAUTHENTICATED'), () => json(ME)],
      'POST /auth/register': () => json(ME, 201),
      'POST /auth/login': loggedIn,
    })
    renderApp('/register')

    await fillForm()

    expect(await screen.findByText('Welcome, Sara Khan')).toBeInTheDocument()
    const registerCall = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/register')!
    expect(JSON.parse(registerCall[1]!.body as string)).toEqual({
      name: 'Sara Khan',
      email: 'sara@example.test',
      password: 'a long passphrase',
    })
  })

  it('blocks a short password without calling the API', async () => {
    const fetchMock = mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/register')

    await fillForm('short')

    expect(screen.getByText('Password must be at least 12 characters.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('explains 409 when the email is taken', async () => {
    mockApi({
      'GET /me': () => apiError(401, 'UNAUTHENTICATED'),
      'POST /auth/register': () => apiError(409, 'EMAIL_TAKEN'),
    })
    renderApp('/register')

    await fillForm()

    expect(await screen.findByRole('alert')).toHaveTextContent(/already exists/)
    expect(screen.getByText('This email is already registered.')).toBeInTheDocument()
  })

  it('shows 422 field errors from the server', async () => {
    mockApi({
      'GET /me': () => apiError(401, 'UNAUTHENTICATED'),
      'POST /auth/register': () =>
        apiError(422, 'VALIDATION_FAILED', 'bad', {
          fields: [{ path: 'email', issue: 'value_error' }],
        }),
    })
    renderApp('/register')

    await fillForm()

    expect(await screen.findByText('This value is not valid.')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Some fields need attention.')
  })

  it('sends the person to sign in when the follow-up login fails', async () => {
    mockApi({
      'GET /me': () => apiError(401, 'UNAUTHENTICATED'),
      'POST /auth/register': () => json(ME, 201),
      'POST /auth/login': () => apiError(429, 'RATE_LIMITED'),
    })
    renderApp('/register')

    await fillForm()

    expect(await screen.findByText('Account created. Please sign in.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})
