import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ADMIN, page } from '@/test/adminData'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const LIST = 'GET /admin/materials?page=1&page_size=20'

describe('admin routes', () => {
  it('sends a signed-out visitor to /login', async () => {
    mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/admin/materials')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('refuses a student without calling the admin API', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/admin/materials')
    expect(await screen.findByRole('heading', { name: 'Administrators only' })).toBeInTheDocument()
  })

  it('shows an admin the link from home and the admin navigation', async () => {
    mockApi({ 'GET /me': () => json(ADMIN), [LIST]: () => json(page([])) })
    renderApp('/')
    await userEvent.setup().click(await screen.findByRole('link', { name: 'Manage content' }))
    expect(await screen.findByText('Academic overview')).toBeVisible()
    await userEvent.setup().click(screen.getByRole('link', { name: 'Learning materials' }))
    expect(await screen.findByText('No materials.')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Admin' })).toBeInTheDocument()
  })

  it('signs out when the session is lost during an admin call', async () => {
    mockApi({ 'GET /me': () => json(ADMIN), [LIST]: () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/admin/materials')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})
