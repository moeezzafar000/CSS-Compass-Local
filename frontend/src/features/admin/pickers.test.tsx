import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, MATERIAL_DETAIL, MCQ, page, SOURCE, SUBJECT, TOPIC } from '@/test/adminData'
import { CATALOGUE, choose, SOURCE_NAME, SUBJECT_NAME, TOPIC_NAME } from '@/test/catalogue'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const OTHER = 'd'.repeat(24)
const GONE = 'e'.repeat(24)
const OBJECT_ID = /[0-9a-f]{24}|([a-e])\1{23}/

const subjects = () =>
  json({
    items: [
      { id: SUBJECT, code: 'PA', name: SUBJECT_NAME },
      { id: OTHER, code: 'CA', name: 'Current Affairs' },
    ],
  })

describe('names instead of ids', () => {
  it('shows a question by the names of its subject, topics and source', async () => {
    mockApi({ ...CATALOGUE, 'GET /me': me, 'GET /admin/questions/q1': () => json(MCQ) })
    renderApp('/admin/questions/q1')

    expect(await screen.findByText(SOURCE_NAME)).toBeInTheDocument()
    expect(await screen.findByText(TOPIC_NAME)).toBeInTheDocument()
    expect(screen.getByText(SUBJECT_NAME)).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(OBJECT_ID)
  })

  it('keeps a saved value the lists do not have, and lets it be removed', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/materials/m1': () =>
        json({ ...MATERIAL_DETAIL, topic_ids: [TOPIC, GONE], source_id: GONE }),
      'PATCH /admin/materials/m1': () => json({ id: 'm1', revision: 4, status: 'DRAFT' }),
      'GET /admin/materials?page=1&page_size=20': () => json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/m1/edit')

    const gone = await screen.findByRole('checkbox', { name: 'Topic not in this subject' })
    expect(gone).toBeChecked()
    expect(screen.getByRole('option', { name: 'Source not in this list' })).toHaveProperty(
      'selected',
      true,
    )
    expect(document.body.textContent).not.toMatch(OBJECT_ID)

    await user.click(gone)
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(true),
    )
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')!
    // Only what changed: the untouched unknown source is not rewritten.
    expect(JSON.parse(call[1]!.body as string)).toEqual({
      expected_revision: 3,
      topic_ids: [TOPIC],
    })
  })

  it('clears the topics when the subject changes, and can be worked with the keyboard', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${OTHER}`]: () => json({ items: [] }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')

    expect(await screen.findByText('Choose a subject first.')).toBeInTheDocument()
    await choose(user, 'Subject', SUBJECT_NAME)
    const topic = await screen.findByRole('checkbox', { name: TOPIC_NAME })
    topic.focus()
    await user.keyboard(' ')
    expect(topic).toBeChecked()

    await choose(user, 'Subject', 'Current Affairs')
    expect(await screen.findByText('This subject has no topics.')).toBeInTheDocument()
    await choose(user, 'Subject', SUBJECT_NAME)
    expect(await screen.findByRole('checkbox', { name: TOPIC_NAME })).not.toBeChecked()
    expect(screen.queryByRole('option', { name: SOURCE })).not.toBeInTheDocument()
  })

  it('lets a student narrow study suggestions by subject name', async () => {
    const answer = {
      message: 'Guidance only.',
      rule_version: 'M04-R1',
      items: [],
      snapshot_id: null,
      recorded_at: null,
    }
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': () => json(ME),
      'GET /me/recommendations': () => json(answer),
      [`GET /me/recommendations?subject_id=${SUBJECT}`]: () => json(answer),
    })
    const user = userEvent.setup()
    renderApp('/recommendations')
    await user.click(await screen.findByRole('button', { name: 'Filters' }))

    await choose(user, 'Subject', SUBJECT_NAME)
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
        `/api/v1/me/recommendations?subject_id=${SUBJECT}`,
      ),
    )
  })
})
