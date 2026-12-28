import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, MATERIAL, page } from '@/test/adminData'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const LIST = 'GET /admin/materials?page=1&page_size=20'
const PENDING = { ...MATERIAL, status: 'PENDING_REVIEW' }

describe('MaterialsPage', () => {
  it('filters by status and type and pages through results', async () => {
    mockApi({
      'GET /me': me,
      [LIST]: () => json(page([MATERIAL], 45)),
      'GET /admin/materials?page=2&page_size=20': () =>
        json(page([{ ...MATERIAL, id: 'm2', title: 'Second page' }], 45, 2)),
      'GET /admin/materials?status=PUBLISHED&page=1&page_size=20': () => json(page([])),
      'GET /admin/materials?status=PUBLISHED&type=BOOK&page=1&page_size=20': () =>
        json(page([{ ...MATERIAL, title: 'A book' }])),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials')

    expect(await screen.findByText('Page 1 of 3 (45 total)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { name: 'Second page' })).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Status'), 'PUBLISHED')
    expect(await screen.findByText('No materials.')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Type'), 'BOOK')
    expect(await screen.findByRole('heading', { name: 'A book' })).toBeInTheDocument()
  })

  it('requires a reason to reject, then sends the revision and CSRF token', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      [LIST]: () => json(page([PENDING])),
      'POST /admin/content/resource/m1/review': () =>
        json({ id: 'm1', status: 'REJECTED', revision: 4 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials')

    await user.click(await screen.findByRole('button', { name: `Reject: ${MATERIAL.title}` }))
    await user.click(screen.getByRole('button', { name: 'Confirm reject' }))
    expect(screen.getByText('Give a reason.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Reason to reject'), 'Wrong source')
    await user.click(screen.getByRole('button', { name: 'Confirm reject' }))

    const call = fetchMock.mock.calls.find(([url]) => url.endsWith('/review'))!
    expect(JSON.parse(call[1]!.body as string)).toEqual({
      decision: 'REJECT',
      expected_revision: 3,
      reason: 'Wrong source',
    })
    expect(call[1]!.headers).toHaveProperty('X-CSRF-Token', 'tok')
  })

  it('withdraws a published material with DELETE', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      [LIST]: () => json(page([{ ...MATERIAL, status: 'PUBLISHED' }])),
      'DELETE /admin/materials/m1': () => new Response(null, { status: 204 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials')

    await user.click(await screen.findByRole('button', { name: `Withdraw: ${MATERIAL.title}` }))
    await user.type(screen.getByLabelText('Reason to withdraw'), 'Outdated')
    await user.click(screen.getByRole('button', { name: 'Confirm withdraw' }))

    const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'DELETE')!
    expect(JSON.parse(call[1]!.body as string)).toEqual({
      expected_revision: 3,
      reason: 'Outdated',
    })
  })

  it('explains a revision conflict', async () => {
    mockApi({
      'GET /me': me,
      [LIST]: () => json(page([PENDING])),
      'POST /admin/content/resource/m1/review': () =>
        apiError(409, 'REVISION_CONFLICT', 'Someone else changed this item.'),
    })
    renderApp('/admin/materials')

    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: `Approve: ${MATERIAL.title}` }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Someone else changed this item. Reload to see the latest version.',
    )
  })

  it.each([
    [403, 'FORBIDDEN', 'You do not have permission to do this.'],
    [429, 'RATE_LIMITED', 'Too many attempts. Try again in 30 seconds.'],
  ])('shows a message for %i', async (status, code, text) => {
    mockApi({
      'GET /me': me,
      [LIST]: () => apiError(status, code, 'x', { headers: { 'Retry-After': '30' } }),
    })
    renderApp('/admin/materials')
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
  })
})
