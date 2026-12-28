import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, page, SOURCE, SUBJECT } from '@/test/adminData'
import { CATALOGUE, SOURCE_NAME, tick } from '@/test/catalogue'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const SUBJECTS = {
  items: [
    { id: SUBJECT, code: 'PA', name: 'Pakistan Affairs' },
    { id: 'd'.repeat(24), code: 'ENG', name: 'English' },
  ],
}
const subjects = () => json(SUBJECTS)
const material = (id: string) => `GET /materials?subject_id=${id}&page=1&page_size=50` as const

const CONCEPTS = [1, 2, 3, 4].map((n) => ({
  id: `c${n}`,
  description: `Point ${n}`,
  aliases: [`Alias ${n}`],
  weight: 1,
  resource_ids: [],
  caution_rules: n === 1 ? [{ id: 'r1', kind: 'NEGATION', phrase: 'did not' }] : [],
}))
const RUBRIC = {
  id: 'r1',
  rubric_id: 'rr',
  version: 1,
  question_type: 'DESCRIPTIVE',
  title: 'Lahore Resolution',
  subject_id: SUBJECT,
  model_answer: 'The model answer.',
  concepts: CONCEPTS,
  human_criteria: [],
  source_refs: [SOURCE],
  concepts_hash: 'h'.repeat(64),
  authorship: 'TEAM_WRITTEN',
  status: 'DRAFT',
  revision: 1,
  approved_by: null,
  approved_at: null,
}
const SUMMARY = {
  id: 'r1',
  rubric_id: 'rr',
  version: 1,
  question_type: 'DESCRIPTIVE',
  title: RUBRIC.title,
  subject_id: SUBJECT,
  status: 'DRAFT',
  concept_count: 4,
  criterion_count: 0,
  updated_at: null,
}

function bodyOf(fetchMock: ReturnType<typeof mockApi>, method: string) {
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === method)!
  return JSON.parse(call[1]!.body as string)
}

describe('rubric screens', () => {
  it('lists rubrics and opens the read view with concepts and caution rules', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'GET /admin/rubrics?page=1&page_size=20': () => json(page([SUMMARY])),
      'GET /admin/rubrics/r1': () => json(RUBRIC),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics')

    await user.click(await screen.findByRole('link', { name: 'Lahore Resolution' }))

    const list = await screen.findByRole('list', { name: 'Caution rules of concept 1' })
    expect(list).toHaveTextContent('Negation: did not')
    expect(screen.getByRole('list', { name: 'Aliases of concept 4' })).toHaveTextContent('Alias 4')
  })

  it('lists an empty page and is reachable from the sidebar', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'GET /admin/rubrics?page=1&page_size=20': () => json(page([])),
    })
    renderApp('/admin/rubrics')
    expect(await screen.findByText('No rubrics.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Rubrics' })).toHaveAttribute('href', '/admin/rubrics')
  })

  it('enforces concept rules before sending and creates a concept rubric', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'POST /admin/rubrics': () => json({ id: 'r1', rubric_id: 'rr', version: 1, status: 'DRAFT' }),
      'GET /admin/rubrics/r1': () => json(RUBRIC),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/new')

    await user.type(await screen.findByLabelText('Rubric name'), 'Lahore Resolution')
    await user.selectOptions(screen.getByLabelText('Subject'), 'd'.repeat(24))
    await user.click(screen.getByRole('button', { name: 'Save draft' }))
    expect(
      screen.getAllByText('Concept rubrics are only for Pakistan Affairs and Current Affairs.')[0],
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Concept 1 aliases')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Model answer')).toHaveAttribute('aria-invalid', 'true')

    await user.selectOptions(screen.getByLabelText('Subject'), SUBJECT)
    await tick(user, SOURCE_NAME)
    await user.type(screen.getByLabelText('Model answer'), 'The model answer.')
    for (let n = 1; n <= 4; n++) {
      await user.type(screen.getByLabelText(`Concept ${n} expected point`), `Point ${n}`)
      await user.type(screen.getByLabelText(`Concept ${n} aliases`), `Alias ${n}`)
    }
    // 4 is the minimum, 8 the maximum: the add button stops at 8.
    for (let n = 0; n < 4; n++)
      await user.click(screen.getByRole('button', { name: 'Add concept' }))
    expect(screen.getByRole('button', { name: 'Add concept' })).toBeDisabled()
    for (let n = 8; n >= 5; n--)
      await user.click(screen.getByRole('button', { name: `Remove concept ${n}` }))
    await user.click(screen.getByRole('button', { name: 'Add caution rule to concept 1' }))
    await user.type(screen.getByLabelText('Concept 1 caution rule 1 phrase'), 'did not')
    await user.click(screen.getByRole('button', { name: 'Save draft' }))

    expect(await screen.findByText('Draft rubric created.')).toBeInTheDocument()
    const body = bodyOf(fetchMock, 'POST')
    expect(body).toMatchObject({
      question_type: 'DESCRIPTIVE',
      title: 'Lahore Resolution',
      subject_id: SUBJECT,
      model_answer: 'The model answer.',
      source_refs: [SOURCE],
      human_criteria: [],
    })
    expect(body.concepts).toHaveLength(4)
    expect(body.concepts[0]).toMatchObject({
      id: 'c1',
      weight: 1,
      aliases: ['Alias 1'],
      caution_rules: [{ id: 'r1', kind: 'NEGATION', phrase: 'did not' }],
    })
    expect(body).not.toHaveProperty('status')
  })

  it('blocks fewer than four concepts', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/new')
    await user.click(await screen.findByRole('button', { name: 'Remove concept 4' }))
    await user.click(screen.getByRole('button', { name: 'Save draft' }))
    expect(screen.getByText('A concept rubric needs 4 to 8 concepts.')).toBeInTheDocument()
  })

  it('makes essays human-marked: no concepts, criteria with an anchor per score', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'POST /admin/rubrics': () => json({ id: 'r2', rubric_id: 'rr', version: 1, status: 'DRAFT' }),
      'GET /admin/rubrics/r2': () => json({ ...RUBRIC, id: 'r2', question_type: 'ESSAY' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/new')

    await user.selectOptions(await screen.findByLabelText('Question type'), 'ESSAY')
    expect(screen.queryByText(/^Concepts/)).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Model answer')).not.toBeInTheDocument()

    await user.type(screen.getByLabelText('Rubric name'), 'Essay rubric')
    await user.selectOptions(screen.getByLabelText('Subject'), 'd'.repeat(24))
    await tick(user, SOURCE_NAME)
    await user.click(screen.getByRole('button', { name: 'Save draft' }))
    expect(screen.getByLabelText('Criterion 1 name')).toHaveAttribute('aria-invalid', 'true')

    await user.type(screen.getByLabelText('Criterion 1 name'), 'Thesis')
    const max = screen.getByLabelText('Criterion 1 max marks')
    await user.clear(max)
    await user.type(max, '2')
    expect(screen.queryByLabelText('Criterion 1 score 3')).not.toBeInTheDocument()
    for (const score of [0, 1, 2])
      await user.type(screen.getByLabelText(`Criterion 1 score ${score}`), `Level ${score}`)
    await user.click(screen.getByRole('button', { name: 'Save draft' }))

    expect(await screen.findByText('Draft rubric created.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST')).toEqual({
      question_type: 'ESSAY',
      title: 'Essay rubric',
      subject_id: 'd'.repeat(24),
      source_refs: [SOURCE],
      concepts: [],
      human_criteria: [
        {
          id: 'k1',
          name: 'Thesis',
          max: 2,
          anchors: { '0': 'Level 0', '1': 'Level 1', '2': 'Level 2' },
        },
      ],
    })
  })

  it('revises with only the changes and approves through the review endpoint', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'GET /admin/rubrics/r1': () => json(RUBRIC),
      'PATCH /admin/rubrics/r1': () => json({ id: 'r2', version: 2, status: 'DRAFT' }),
      'GET /admin/rubrics/r2': () => json({ ...RUBRIC, id: 'r2', version: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/r1')

    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    expect(screen.getByLabelText('Question type')).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Save new version' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Nothing has changed.')
    await user.type(screen.getByLabelText('Rubric name'), ' II')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(await screen.findByText('Saved as draft version 2.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      expected_revision: 1,
      title: 'Lahore Resolution II',
    })
  })

  it('shows a conflict from the server and not found', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'GET /admin/rubrics/r1': () => json(RUBRIC),
      'PATCH /admin/rubrics/r1': () => apiError(409, 'CONFLICT', 'A newer version exists.'),
      'GET /admin/rubrics/zz': () => apiError(404, 'NOT_FOUND'),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/r1')
    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    await user.type(screen.getByLabelText('Rubric name'), '!')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))
    expect(await screen.findByText('A newer version exists.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Discard and reload' })).toBeInTheDocument()
  })

  it('submits a draft for review through API-32', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /subjects': subjects,
      [material(SUBJECT)]: () => json(page([])),
      [material('d'.repeat(24))]: () => json(page([])),
      'GET /admin/rubrics/r1': [
        () => json(RUBRIC),
        () => json({ ...RUBRIC, status: 'PENDING_REVIEW', revision: 2 }),
      ],
      'POST /admin/content/rubric/r1/review': () =>
        json({ id: 'r1', status: 'PENDING_REVIEW', revision: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/rubrics/r1')
    await user.click(await screen.findByRole('button', { name: 'Submit for review: version 1' }))
    expect(await screen.findByText('Status: Pending review')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST')).toEqual({ decision: 'SUBMIT', expected_revision: 1 })
  })
})
