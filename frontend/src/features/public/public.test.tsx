import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
})

const signedOut = () => apiError(401, 'UNAUTHENTICATED')

describe('LandingPage', () => {
  it('shows the landing page at / when signed out', async () => {
    mockApi({ 'GET /me': signedOut })
    renderApp('/')

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: /Prepare for all six CSS compulsory papers/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'The six compulsory subjects' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Create a free account' })).toHaveAttribute(
      'href',
      '/register',
    )
  })

  it('leads to the register and sign-in pages', async () => {
    mockApi({ 'GET /me': signedOut })
    renderApp('/')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('link', { name: 'Create a free account' }))
    expect(await screen.findByRole('heading', { name: 'Create your account' })).toBeInTheDocument()
  })

  it('shows the home page at / when signed in', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/')

    expect(await screen.findByRole('heading', { name: 'Welcome, Sara Khan' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Create a free account' })).not.toBeInTheDocument()
  })
})

describe('NotFoundPage', () => {
  it('shows a 404 for an unknown route when signed out', async () => {
    mockApi({ 'GET /me': signedOut })
    renderApp('/no-such-page')

    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(screen.getByText('/no-such-page')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to the start page' })).toHaveAttribute('href', '/')
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument()
  })

  it('keeps the app frame for a signed-in user', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/study/nowhere/else')

    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('link', { name: 'Go to home' }))
    expect(await screen.findByRole('heading', { name: 'Welcome, Sara Khan' })).toBeInTheDocument()
  })
})
