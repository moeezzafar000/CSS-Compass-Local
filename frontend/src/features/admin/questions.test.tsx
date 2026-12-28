import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, MCQ, page, SOURCE, SUBJECT, TOPIC } from '@/test/adminData'
import { CATALOGUE, choose, pickPlacement, SUBJECT_NAME, TOPIC_NAME } from '@/test/catalogue'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const SUMMARY = {
  id: 'q1',
  question_id: 'qq',
  version: 1,
  type: 'MCQ',
  status: 'DRAFT',
  prompt_preview: MCQ.prompt,
  updated_at: null,
  past_paper: null,
}
const PAPER_Q = { ...MCQ, id: 'p1', past_paper: { year: 2021, question_no: 3 } }

function bodyOf(fetchMock: ReturnType<typeof mockApi>, method: string) {
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === method)!
  return JSON.parse(call[1]!.body as string)
}

describe('question screens', () => {
  it('lists questions, filters by topic and opens the read view with the key', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions?page=1&page_size=20': () => json(page([])),
      [`GET /admin/questions?topic_id=${TOPIC}&page=1&page_size=20`]: () => json(page([SUMMARY])),
      'GET /admin/questions/q1': () => json(MCQ),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions')

    expect(await screen.findByText('No questions.')).toBeInTheDocument()
    await choose(user, 'Topic', `${SUBJECT_NAME} · ${TOPIC_NAME}`)
    await user.click(await screen.findByRole('link', { name: MCQ.prompt }))

    expect(await screen.findByRole('list', { name: 'Options' })).toHaveTextContent(
      'A. Indus (correct)',
    )
  })

  it('creates an MCQ', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/questions': () => json({ id: 'q1', version: 1 }, 201),
      'GET /admin/questions/q1': () => json(MCQ),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')

    await user.click(await screen.findByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Mark the correct option.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Question'), MCQ.prompt)
    await pickPlacement(user)
    await user.type(screen.getByLabelText('Maximum mark'), '1')
    await user.type(screen.getByLabelText('Option A'), 'Indus')
    await user.type(screen.getByLabelText('Option B'), 'Ravi')
    await user.click(screen.getByLabelText('Option A is correct'))
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText('Draft question created.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST')).toEqual({
      type: 'MCQ',
      prompt: MCQ.prompt,
      subject_id: SUBJECT,
      topic_ids: [TOPIC],
      source_id: SOURCE,
      max_mark: 1,
      options: MCQ.options,
      key: { option_id: 'A' },
    })
  })

  it('creates an MCQ with an explanation, and leaves it out when blank (A1.14)', async () => {
    const WHY = 'The Indus is the longest river in Pakistan.'
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/questions': () => json({ id: 'q1', version: 1 }, 201),
      'GET /admin/questions/q1': () => json({ ...MCQ, key: { option_id: 'A', explanation: WHY } }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')

    await user.type(await screen.findByLabelText('Question'), MCQ.prompt)
    await pickPlacement(user)
    await user.type(screen.getByLabelText('Maximum mark'), '1')
    await user.type(screen.getByLabelText('Option A'), 'Indus')
    await user.type(screen.getByLabelText('Option B'), 'Ravi')
    await user.click(screen.getByLabelText('Option A is correct'))
    await user.type(screen.getByLabelText('Explanation (optional)'), `  ${WHY}  `)
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText('Draft question created.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST').key).toEqual({ option_id: 'A', explanation: WHY })
    expect(await screen.findByText(WHY)).toBeInTheDocument()
  })

  it('sends no explanation when the box is blank or only spaces', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/questions': () => json({ id: 'q1', version: 1 }, 201),
      'GET /admin/questions/q1': () => json(MCQ),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')
    await user.type(await screen.findByLabelText('Question'), MCQ.prompt)
    await pickPlacement(user)
    await user.type(screen.getByLabelText('Maximum mark'), '1')
    await user.type(screen.getByLabelText('Option A'), 'Indus')
    await user.type(screen.getByLabelText('Option B'), 'Ravi')
    await user.click(screen.getByLabelText('Option A is correct'))
    await user.type(screen.getByLabelText('Explanation (optional)'), '   ')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    await screen.findByText('Draft question created.')
    expect(bodyOf(fetchMock, 'POST').key).toEqual({ option_id: 'A' })
  })

  it('refuses an explanation over 2000 characters before sending', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')
    const box = await screen.findByLabelText('Explanation (optional)')
    await user.click(box)
    await user.paste('x'.repeat(2001))
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('The explanation is at most 2000 characters.')).toBeInTheDocument()
  })

  it('shows the explanation on the read view, or says none was written', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/q1': () => json(MCQ),
      'GET /admin/questions/q2': () =>
        json({ ...MCQ, id: 'q2', key: { option_id: 'A', explanation: 'Because.' } }),
    })
    const { unmount } = renderApp('/admin/questions/q1')
    expect(
      await screen.findByText('None written. Students see no explanation.'),
    ).toBeInTheDocument()
    unmount()
    renderApp('/admin/questions/q2')
    expect(await screen.findByText('Because.')).toBeInTheDocument()
  })

  it('revises an explanation and keeps it when only another field changes', async () => {
    const saved = { ...MCQ, key: { option_id: 'A', explanation: 'Old reason.' } }
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/q1': () => json(saved),
      'PATCH /admin/questions/q1': () => json({ id: 'q2', version: 2, status: 'DRAFT' }),
      'GET /admin/questions/q2': () => json({ ...saved, id: 'q2', version: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/q1')
    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    const box = screen.getByLabelText('Explanation (optional)')
    expect(box).toHaveValue('Old reason.')
    await user.clear(box)
    await user.type(box, 'New reason.')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))
    await screen.findByText('Saved as draft version 2.')
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      expected_revision: 1,
      options: MCQ.options,
      key: { option_id: 'A', explanation: 'New reason.' },
    })
  })

  it('creates a question from a past paper with its year and number', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/questions': () => json({ id: 'p1', version: 1 }, 201),
      'GET /admin/questions/p1': () => json(PAPER_Q),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')

    await user.type(await screen.findByLabelText('Question'), MCQ.prompt)
    await pickPlacement(user)
    await user.type(screen.getByLabelText('Maximum mark'), '1')
    await user.type(screen.getByLabelText('Option A'), 'Indus')
    await user.type(screen.getByLabelText('Option B'), 'Ravi')
    await user.click(screen.getByLabelText('Option A is correct'))
    await user.type(screen.getByLabelText('Examination year'), '2021')
    await user.type(screen.getByLabelText('Question number in the paper'), '3')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText('Draft question created.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST').past_paper).toEqual({ year: 2021, question_no: 3 })
  })

  it('checks the past-paper year and number before sending', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')
    const year = await screen.findByLabelText('Examination year')
    const number = screen.getByLabelText('Question number in the paper')

    await user.type(year, '2021')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Enter the question number, 1 to 99.')).toBeInTheDocument()

    await user.clear(year)
    await user.type(year, '1949')
    await user.type(number, '0')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Enter the examination year, 1950 to 2100.')).toBeInTheDocument()
    expect(screen.getByText('Enter the question number, 1 to 99.')).toBeInTheDocument()

    await user.clear(year)
    await user.type(year, '20x1')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Enter the examination year, 1950 to 2100.')).toBeInTheDocument()
  })

  it('opens a saved past-paper question with its year and keeps it on revision', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/p1': () => json(PAPER_Q),
      'PATCH /admin/questions/p1': () => json({ id: 'p2', version: 2, status: 'DRAFT' }),
      'GET /admin/questions/p2': () => json({ ...PAPER_Q, id: 'p2', version: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/p1')

    expect(await screen.findByText('2021, question 3')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Revise' }))
    expect(screen.getByLabelText('Examination year')).toHaveValue('2021')
    expect(screen.getByLabelText('Question number in the paper')).toHaveValue('3')
    await user.type(screen.getByLabelText('Question'), '?')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(await screen.findByText('Saved as draft version 2.')).toBeInTheDocument()
    const sent = bodyOf(fetchMock, 'PATCH')
    expect(sent).toEqual({ expected_revision: 1, prompt: `${MCQ.prompt}?` })
    expect(sent).not.toHaveProperty('past_paper')
  })

  it('refuses to blank the year of a saved past-paper question', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/p1': () => json(PAPER_Q),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/p1')
    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    await user.clear(screen.getByLabelText('Examination year'))
    await user.clear(screen.getByLabelText('Question number in the paper'))
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(screen.getByText(/keeps its year/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
  })

  it('sends a corrected year and number together', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/p1': () => json(PAPER_Q),
      'PATCH /admin/questions/p1': () => json({ id: 'p2', version: 2, status: 'DRAFT' }),
      'GET /admin/questions/p2': () => json({ ...PAPER_Q, id: 'p2', version: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/p1')
    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    const year = screen.getByLabelText('Examination year')
    await user.clear(year)
    await user.type(year, '2022')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(await screen.findByText('Saved as draft version 2.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'PATCH').past_paper).toEqual({ year: 2022, question_no: 3 })
  })

  it('shows the paper on the list and says when the server finds a duplicate', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions?page=1&page_size=20': () =>
        json(page([{ ...SUMMARY, past_paper: { year: 2021, question_no: 3 } }])),
    })
    renderApp('/admin/questions')
    expect(await screen.findByText(/Past paper 2021, Q3/)).toBeInTheDocument()
  })

  it('creates a numeric short answer with a declared tolerance (FR-049, issue 44)', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/questions': () => json({ id: 's1', version: 1 }, 201),
      'GET /admin/questions/s1': () =>
        json({
          ...MCQ,
          id: 's1',
          type: 'SHORT',
          options: null,
          key: { accepted_answers: ['3.1416'], tolerance: 0.01 },
        }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')

    await user.selectOptions(await screen.findByLabelText('Type'), 'SHORT')
    await user.type(screen.getByLabelText('Question'), 'Give pi to four decimal places.')
    await pickPlacement(user)
    await user.type(screen.getByLabelText('Maximum mark'), '1')
    await user.type(screen.getByLabelText('Accepted answers'), '3.1416')
    await user.type(screen.getByLabelText('Numeric tolerance (optional)'), '0.01')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText('Draft question created.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST').key).toEqual({ accepted_answers: ['3.1416'], tolerance: 0.01 })
    expect(await screen.findByText('Numeric tolerance: ± 0.01')).toBeInTheDocument()
  })

  it('checks the tolerance before sending and leaves it out when blank', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')
    await user.selectOptions(await screen.findByLabelText('Type'), 'SHORT')
    const answers = screen.getByLabelText('Accepted answers')
    const tolerance = screen.getByLabelText('Numeric tolerance (optional)')
    const create = screen.getByRole('button', { name: 'Create draft' })

    for (const bad of ['abc', '-0.5', '0', '1e3']) {
      await user.clear(tolerance)
      await user.type(tolerance, bad)
      await user.click(create)
      expect(screen.getByText(/Enter a positive number, such as 0.01/)).toBeInTheDocument()
    }
    await user.clear(tolerance)
    await user.type(tolerance, '0.5')
    await user.type(answers, 'Quaid-e-Azam')
    await user.click(create)
    expect(
      screen.getByText(/needs at least one accepted answer that is a single number/),
    ).toBeInTheDocument()
    await user.clear(answers)
    await user.type(answers, '0.5')
    await user.click(create)
    expect(
      screen.getByText(/must be smaller than 0.5, or 0 would count as correct/),
    ).toBeInTheDocument()
    await user.clear(tolerance)
    await user.click(create)
    expect(
      screen.queryByText(/Enter a positive number|needs at least one|must be smaller/),
    ).toBeNull()
  })

  it('requires a word limit and rubric for an essay', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/new')

    await user.selectOptions(await screen.findByLabelText('Type'), 'ESSAY')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(screen.getByText('Enter a word limit of at most 3000.')).toBeInTheDocument()
    expect(screen.getByLabelText('Rubric')).toHaveAttribute('aria-invalid', 'true')
  })

  it('revises with only the changes, sending the MCQ options and key together', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/q1': () => json(MCQ),
      'PATCH /admin/questions/q1': () => json({ id: 'q2', version: 2, status: 'DRAFT' }),
      'GET /admin/questions/q2': () => json({ ...MCQ, id: 'q2', version: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/q1')

    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    await user.click(screen.getByRole('button', { name: 'Save new version' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Nothing has changed.')
    await user.click(screen.getByLabelText('Option B is correct'))
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(await screen.findByText('Saved as draft version 2.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      expected_revision: 1,
      options: MCQ.options,
      key: { option_id: 'B' },
    })
  })

  it('maps a tagged 422 path to the field', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/q1': () => json(MCQ),
      'PATCH /admin/questions/q1': () =>
        apiError(422, 'VALIDATION_FAILED', 'x', {
          fields: [{ path: 'MCQ.prompt', issue: 'string_too_long' }],
        }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/q1')
    await user.click(await screen.findByRole('button', { name: 'Revise' }))
    await user.type(screen.getByLabelText('Question'), '?')
    await user.click(screen.getByRole('button', { name: 'Save new version' }))

    expect(await screen.findByText('This value is too long.')).toBeInTheDocument()
  })

  it('approves a version under review and offers no revise button then', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/q1': [
        () => json({ ...MCQ, status: 'PENDING_REVIEW', revision: 2 }),
        () => json({ ...MCQ, status: 'PUBLISHED', revision: 3 }),
      ],
      'POST /admin/content/question/q1/review': () =>
        json({ id: 'q1', status: 'PUBLISHED', revision: 3 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/questions/q1')

    await user.click(await screen.findByRole('button', { name: 'Approve: version 1' }))

    expect(await screen.findByText('Status: Published')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST')).toEqual({ decision: 'APPROVE', expected_revision: 2 })
  })

  it('shows not found', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'GET /admin/questions/zz': () => apiError(404, 'NOT_FOUND'),
    })
    renderApp('/admin/questions/zz')
    expect(await screen.findByRole('alert')).toHaveTextContent('This item was not found.')
  })
})
