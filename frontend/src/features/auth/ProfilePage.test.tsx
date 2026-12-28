import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const SAVED = {
  ...ME,
  preferences: { target_exam_year: 2027, optional_subjects: ['Psychology'] },
}

describe('ProfilePage', () => {
  it('sends anonymous visitors to /login', async () => {
    mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/account')

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByText(/session ended/i)).not.toBeInTheDocument()
  })

  it('shows an empty subject list and saves name and preferences', async () => {
    setCsrfToken('csrf-1')
    const fetchMock = mockApi({ 'GET /me': () => json(ME), 'PATCH /me': () => json(SAVED) })
    renderApp('/account')
    const user = userEvent.setup()

    expect(await screen.findByText('No optional subjects added yet.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Target exam year'), '2027')
    await user.type(screen.getByLabelText('Add a subject'), ' Psychology {Enter}')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Profile saved.')).toBeInTheDocument()
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'PATCH')!
    expect(JSON.parse(init!.body as string)).toEqual({
      name: 'Sara Khan',
      preferences: { target_exam_year: 2027, optional_subjects: ['Psychology'] },
    })
    expect(init!.headers).toHaveProperty('X-CSRF-Token', 'csrf-1')
  })

  it('removes a subject and refuses a duplicate', async () => {
    mockApi({ 'GET /me': () => json(SAVED) })
    renderApp('/account')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Add a subject'), 'psychology')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByText('That subject is already in your list.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Remove Psychology' }))
    expect(screen.getByText('No optional subjects added yet.')).toBeInTheDocument()
  })

  it('validates before calling the server', async () => {
    const fetchMock = mockApi({ 'GET /me': () => json(ME) })
    renderApp('/account')
    const user = userEvent.setup()

    await user.clear(await screen.findByLabelText('Full name'))
    await user.type(screen.getByLabelText('Target exam year'), '1999')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(screen.getByText('Enter your name.')).toBeInTheDocument()
    expect(screen.getByText(/Enter a year from 2000 to 2100/)).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('shows a server error', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'PATCH /me': () => apiError(503, 'DEPENDENCY_UNAVAILABLE'),
    })
    renderApp('/account')

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('The server is unavailable')
  })

  it.each(['SESSION_EXPIRED', 'UNAUTHENTICATED'])(
    'returns to login with a notice on 401 %s, then back after signing in',
    async (code) => {
      setCsrfToken('csrf-1')
      mockApi({
        'GET /me': [() => json(ME), () => json(ME)],
        'PATCH /me': () => apiError(401, code),
        'POST /auth/login': () => json({ user: ME, csrf_token: 'csrf-2', expires_at: 'x' }),
      })
      renderApp('/account')
      const user = userEvent.setup()

      await user.click(await screen.findByRole('button', { name: 'Save changes' }))
      expect(
        await screen.findByText('Your session ended. Please sign in again.'),
      ).toBeInTheDocument()

      await user.type(screen.getByLabelText('Email'), ME.email)
      await user.type(screen.getByLabelText('Password'), 'a-test-password')
      await user.click(screen.getByRole('button', { name: 'Sign in' }))
      expect(await screen.findByRole('heading', { name: 'Your profile' })).toBeInTheDocument()
    },
  )

  it('shows the inactive message when a save finds the account inactive', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': [() => json(ME), () => apiError(403, 'ACCOUNT_INACTIVE')],
      'PATCH /me': () => apiError(403, 'ACCOUNT_INACTIVE'),
    })
    renderApp('/account')

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('heading', { name: 'Account not active' })).toBeInTheDocument()
  })
})
