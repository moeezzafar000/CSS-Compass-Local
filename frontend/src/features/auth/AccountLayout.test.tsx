import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

describe('AccountLayout', () => {
  it('is reachable from home and logs out', async () => {
    setCsrfToken('csrf-1')
    mockApi({
      'GET /me': () => json(ME),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    renderApp('/')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('link', { name: 'Your profile and account' }))
    expect(screen.getByRole('heading', { name: 'Your profile' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Log out' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByText(/session ended/i)).not.toBeInTheDocument()
  })
})
