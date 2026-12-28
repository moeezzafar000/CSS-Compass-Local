import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, MCQ, SOURCE, TOPIC } from '@/test/adminData'
import { CATALOGUE, choose, SOURCE_NAME, SUBJECT_NAME, tick, TOPIC_NAME } from '@/test/catalogue'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const TEMPLATES = [
  { id: 'EXPLAIN', version: 1, type: 'DESCRIPTIVE', label: 'Explain', example: 'Explain <topic>.' },
  { id: 'ANALYSE', version: 1, type: 'ANALYTICAL', label: 'Analyse', example: 'Analyse <topic>.' },
]
const CREATED = { id: 'q9', question_id: 'qq', version: 1, status: 'DRAFT', generator: 'TEMPLATE' }

describe('draft from a template', () => {
  it('checks the choices, then creates a draft and opens it', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': () => json(ADMIN),
      'GET /admin/questions/templates': () => json(TEMPLATES),
      'POST /admin/questions/generate': () => json(CREATED, 201),
      'GET /admin/questions/q9': () => json({ ...MCQ, id: 'q9', generator: 'TEMPLATE' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/generate')

    expect(await screen.findByText('Example: Explain <topic>.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Choose at least one source.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

    await user.selectOptions(screen.getByLabelText('Template'), 'ANALYSE')
    await choose(user, 'Topic', `${SUBJECT_NAME} · ${TOPIC_NAME}`)
    await tick(user, SOURCE_NAME)
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText(/template \(needs review\)/)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]!.body as string)).toEqual({
      topic_id: TOPIC,
      template_id: 'ANALYSE',
      source_ids: [SOURCE],
    })
  })

  it('shows a server error next to the field', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': () => json(ADMIN),
      'GET /admin/questions/templates': () => json(TEMPLATES),
      'POST /admin/questions/generate': () =>
        apiError(422, 'VALIDATION_FAILED', 'Invalid.', {
          fields: [{ path: 'topic_id', issue: 'unknown' }],
        }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/generate')
    await screen.findByText('Example: Explain <topic>.')
    await choose(user, 'Topic', `${SUBJECT_NAME} · ${TOPIC_NAME}`)
    await tick(user, SOURCE_NAME)
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(await screen.findByText('This value is not valid.')).toBeInTheDocument()
  })
})
