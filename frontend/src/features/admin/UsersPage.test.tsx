import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, page } from '@/test/adminData'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const LIST = 'GET /admin/users?page=1&page_size=20'
const STUDENT = {
  id: 'u2',
  email: 'sara@example.test',
  name: 'Sara Khan',
  role: 'STUDENT',
  status: 'ACTIVE',
  reviewer_capability: false,
  created_at: '2026-12-01T00:00:00Z',
}

describe('UsersPage', () => {
  it('lists accounts, filters by status and protects the admin own row', async () => {
    mockApi({
      'GET /me': me,
      [LIST]: () => json(page([STUDENT, { ...ADMIN }], 2)),
      'GET /admin/users?status=INACTIVE&page=1&page_size=20': () => json(page([])),
    })
    renderApp('/admin/users')

    expect(await screen.findByRole('heading', { name: 'Sara Khan' })).toBeInTheDocument()
    expect(screen.getByText('This is your account.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /: Ada Admin/ })).not.toBeInTheDocument()

    await userEvent.setup().selectOptions(screen.getByLabelText('Status'), 'INACTIVE')
    expect(await screen.findByText('No users.')).toBeInTheDocument()
  })

  it('asks before deactivating, then sends PATCH with the CSRF token', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      [LIST]: () => json(page([STUDENT])),
      'PATCH /admin/users/u2/status': () => json({ ...STUDENT, status: 'INACTIVE' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/users')

    await user.click(await screen.findByRole('button', { name: 'Deactivate: Sara Khan' }))
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
    await user.click(screen.getByRole('button', { name: 'Confirm deactivate: Sara Khan' }))

    const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')!
    expect(JSON.parse(call[1]!.body as string)).toEqual({ status: 'INACTIVE' })
    expect(call[1]!.headers).toHaveProperty('X-CSRF-Token', 'tok')
  })

  it('activates an inactive account without a prompt and hides actions while deletion is pending', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      [LIST]: () =>
        json(
          page([
            { ...STUDENT, status: 'INACTIVE' },
            { ...STUDENT, id: 'u3', name: 'Bilal', status: 'PENDING_DELETION' },
          ]),
        ),
      'PATCH /admin/users/u2/status': () => json({ ...STUDENT, status: 'ACTIVE' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/users')

    await user.click(await screen.findByRole('button', { name: 'Activate: Sara Khan' }))
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')!
    expect(JSON.parse(call[1]!.body as string)).toEqual({ status: 'ACTIVE' })
    expect(screen.queryByRole('button', { name: /: Bilal/ })).not.toBeInTheDocument()
  })

  it('shows the server message on a conflict', async () => {
    mockApi({
      'GET /me': me,
      [LIST]: () => json(page([STUDENT])),
      'PATCH /admin/users/u2/status': () =>
        apiError(409, 'CONFLICT', 'This account is waiting to be deleted.'),
    })
    const user = userEvent.setup()
    renderApp('/admin/users')

    await user.click(await screen.findByRole('button', { name: 'Deactivate: Sara Khan' }))
    await user.click(screen.getByRole('button', { name: 'Confirm deactivate: Sara Khan' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This account is waiting to be deleted.',
    )
  })

  it('shows a message when the list is forbidden', async () => {
    mockApi({ 'GET /me': me, [LIST]: () => apiError(403, 'FORBIDDEN', 'x') })
    renderApp('/admin/users')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'You do not have permission to do this.',
    )
  })
})
