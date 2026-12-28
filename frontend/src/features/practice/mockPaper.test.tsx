import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { AttemptDetail } from '@/api/attempts'
import type { PaperLayout } from '@/api/mockPapers'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'

import { formatMinutes, indexPaper, lockReason } from './paper'

afterEach(() => vi.unstubAllGlobals())

const me = () => json(ME)
const SUBJECT = {
  id: 'a'.repeat(24),
  code: 'PA',
  name: 'Pakistan Affairs',
  group: 'COMPULSORY',
  syllabus_version: '2026',
  available_content_count: 12,
  display_order: 1,
}

const LAYOUT: PaperLayout = {
  title: 'Pakistan Affairs: mock paper',
  instructions: [],
  total_marks: 12,
  total_minutes: 40,
  full_size: false,
  notes: ['The question bank is not big enough for the full paper yet.'],
  sections: [
    {
      key: 'PART_I',
      title: 'Part I (MCQs)',
      instructions: ['Choose the best option for each question.'],
      question_ids: ['m1'],
      numbers: ['1 (i)'],
      question_count: 1,
      attempt: 1,
      compulsory: true,
      max_mark: 2,
      minutes: 10,
      closes_at: '2026-12-07T10:10:00Z',
      opens_after: null,
    },
    {
      key: 'PART_II',
      title: 'Part II',
      instructions: ['Attempt only 1 of these 2 questions.'],
      question_ids: ['w1', 'w2'],
      numbers: ['2', '3'],
      question_count: 2,
      attempt: 1,
      compulsory: false,
      max_mark: 10,
      minutes: null,
      closes_at: null,
      opens_after: 'PART_I',
    },
  ],
}

const ATTEMPT: AttemptDetail = {
  id: 'b'.repeat(24),
  mode: 'MOCK_PAPER',
  subject_id: SUBJECT.id,
  topic_ids: [],
  status: 'IN_PROGRESS',
  started_at: '2026-12-07T10:00:00Z',
  deadline: '2026-12-07T10:40:00Z',
  time_limit_minutes: 40,
  revision: 0,
  questions: [
    {
      question_id: 'm1',
      version: 1,
      type: 'MCQ',
      prompt: 'Which year was the Lahore Resolution passed?',
      options: [
        { id: 'o1', text: '1940' },
        { id: 'o2', text: '1947' },
      ],
      max_mark: 2,
      word_limit: null,
      marking_mode: 'AUTOMATIC',
    },
    ...['w1', 'w2'].map((id, i) => ({
      question_id: id,
      version: 1,
      type: 'DESCRIPTIVE' as const,
      prompt: `Written question ${i + 2}`,
      options: null,
      max_mark: 10,
      word_limit: 400,
      marking_mode: 'FEEDBACK_ONLY' as const,
    })),
  ],
  paper: LAYOUT,
  responses: [],
  server_time: '2026-12-07T10:00:05Z',
  submitted_at: null,
  submission_reason: null,
}
const URL = `GET /attempts/${ATTEMPT.id}`

describe('paper helpers', () => {
  it('formats minutes and numbers the questions', () => {
    expect(formatMinutes(180)).toBe('3 hours')
    expect(formatMinutes(121)).toBe('2 hours 1 min')
    expect(formatMinutes(8)).toBe('8 minutes')
    const index = indexPaper(LAYOUT)
    expect(index.numberOf).toEqual({ m1: '1 (i)', w1: '2', w2: '3' })
    expect(index.timed?.key).toBe('PART_I')
  })

  it('explains why a question is locked', () => {
    const index = indexPaper(LAYOUT)
    const [, partTwo] = LAYOUT.sections
    expect(lockReason(partTwo, index, false, false, 0)).toMatch(/opens once you hand in/)
    expect(lockReason(partTwo, index, true, false, 0)).toBeNull()
    expect(lockReason(partTwo, index, true, false, 1)).toMatch(/Clear one of them/)
    expect(lockReason(partTwo, index, true, true, 1)).toBeNull()
    expect(lockReason(LAYOUT.sections[0], index, true, true, 1)).toMatch(/collected/)
  })
})

describe('mock paper setup', () => {
  it('shows the paper outline and starts a mock paper without a question count', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': () => json({ items: [SUBJECT] }),
      'POST /auth/csrf': () => json({}),
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      [`GET /mock-papers/${SUBJECT.id}`]: () => json({ subject_id: SUBJECT.id, layout: LAYOUT }),
      'POST /attempts': () => json(ATTEMPT, 201),
      [URL]: () => json(ATTEMPT),
    })
    renderApp('/practice')
    await userEvent.click(await screen.findByRole('radio', { name: /Practice paper/ }))
    await userEvent.click(screen.getByRole('radio', { name: /Pakistan Affairs/ }))
    expect(await screen.findByText(/12 marks/)).toBeInTheDocument()
    expect(screen.getByText(/collected after 10 minutes/)).toBeInTheDocument()
    expect(screen.getByText(/not big enough for the full paper/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Start practice paper' }))
    expect(await screen.findByText(/Question 1 \(i\)/)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]!.body as string)).toEqual({
      mode: 'MOCK_PAPER',
      subject_id: SUBJECT.id,
      timed: true,
    })
  })
})

describe('mock paper quiz', () => {
  it('locks Part II until Part I is handed in, then opens it', async () => {
    const closes: string[] = []
    mockApi({
      'GET /me': me,
      'GET /subjects': () => json({ items: [SUBJECT] }),
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      [URL]: () => json(ATTEMPT),
      [`POST /attempts/${ATTEMPT.id}/sections/PART_I/close`]: () => {
        closes.push('PART_I')
        return json({
          attempt_id: ATTEMPT.id,
          section_key: 'PART_I',
          closes_at: '2026-12-07T10:01:00Z',
          revision: 1,
        })
      },
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText(/Question 1 \(i\)/)).toBeInTheDocument()
    expect(screen.getByText('Choose the best option for each question.')).toBeInTheDocument()
    expect(screen.getByLabelText(/Part I \(MCQs\): .* left/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Question 2, not answered' }))
    expect(await screen.findByText(/opens once you hand in/)).toBeInTheDocument()
    expect(screen.getByLabelText('Your answer')).toHaveAttribute('readonly')

    await userEvent.click(screen.getByRole('button', { name: /^Hand in Part I/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Hand it in' }))
    await waitFor(() => expect(closes).toEqual(['PART_I']))
    await waitFor(() =>
      expect(screen.queryByText(/opens once you hand in/)).not.toBeInTheDocument(),
    )
    expect(screen.getByLabelText('Your answer')).not.toHaveAttribute('readonly')
  })

  it('stops a further choice in Part II and groups the palette by part', async () => {
    const answered: AttemptDetail = {
      ...ATTEMPT,
      server_time: '2026-12-07T10:30:00Z',
      responses: [
        {
          question_id: 'w1',
          answer_text: 'My answer',
          selected_option_id: null,
          saved_at: '2026-12-07T10:20:00Z',
        },
      ],
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': () => json({ items: [SUBJECT] }),
      [URL]: () => json(answered),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('1 of 1 chosen', { exact: false })).toBeInTheDocument()
    expect(screen.getByText(/All compulsory/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Question 3, not answered' }))
    expect(await screen.findByText(/You have answered 1 questions in Part II/)).toBeInTheDocument()
  })
})

describe('mock paper result', () => {
  it('shows marks by part and no total when a part has only feedback', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': () => json({ items: [SUBJECT] }),
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [`GET /attempts/${ATTEMPT.id}/results`]: () =>
        json({
          attempt_id: ATTEMPT.id,
          status: 'COMPLETED_PARTIAL',
          evaluation_revision: 1,
          items: [],
          overall_mark: null,
          max_mark: 12,
          message: '',
          submitted_at: '2026-12-07T10:05:00Z',
          evaluated_at: null,
        }),
      [`GET /attempts/${ATTEMPT.id}/paper-results`]: () =>
        json({
          attempt_id: ATTEMPT.id,
          status: 'COMPLETED_PARTIAL',
          title: LAYOUT.title,
          total_mark: null,
          total_max: 12,
          message: 'Parts without one are not zeros.',
          sections: [
            {
              key: 'PART_I',
              title: 'Part I (MCQs)',
              attempt: 1,
              answered: 1,
              unanswered_required: 0,
              awaiting_mark: 0,
              mark: 2,
              max_mark: 2,
              questions: [],
              marked_mark: 2,
              marked_max: 2,
              unmarked: 0,
              unmarked_max: 0,
            },
            {
              key: 'PART_II',
              title: 'Part II',
              attempt: 1,
              answered: 1,
              unanswered_required: 0,
              awaiting_mark: 1,
              mark: null,
              max_mark: 10,
              questions: [],
              marked_mark: null,
              marked_max: 0,
              unmarked: 1,
              unmarked_max: 10,
            },
          ],
          subtotal: {
            mark: 2,
            max_mark: 2,
            unmarked_questions: 1,
            unmarked_max: 10,
            summary: '2/2 objective marks · writing unmarked',
          },
        }),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Your paper by part')).toBeInTheDocument()
    expect(screen.getByText('2 / 2')).toBeInTheDocument()
    expect(screen.getByText('Not marked yet')).toBeInTheDocument()
    expect(screen.getByTestId('paper-subtotal')).toHaveTextContent(
      'So far: 2/2 objective marks · writing unmarked',
    )
    expect(screen.getByText('No total (out of 12)')).toBeInTheDocument()
    expect(screen.queryByText(/^0 \//)).not.toBeInTheDocument()
  })

  it('shows a blank mixed paper as a real 0 of the objective marks with writing unmarked', async () => {
    const part = (key: string, title: string, extra: object) => ({
      key,
      title,
      attempt: 1,
      answered: 0,
      unanswered_required: 1,
      awaiting_mark: 0,
      questions: [],
      ...extra,
    })
    mockApi({
      'GET /me': me,
      'GET /subjects': () => json({ items: [SUBJECT] }),
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [`GET /attempts/${ATTEMPT.id}/results`]: () =>
        json({
          attempt_id: ATTEMPT.id,
          status: 'COMPLETED_PARTIAL',
          evaluation_revision: 1,
          items: [],
          overall_mark: null,
          max_mark: 12,
          message: '',
          submitted_at: '2026-12-07T10:05:00Z',
          evaluated_at: null,
        }),
      [`GET /attempts/${ATTEMPT.id}/paper-results`]: () =>
        json({
          attempt_id: ATTEMPT.id,
          status: 'COMPLETED_PARTIAL',
          title: LAYOUT.title,
          total_mark: null,
          total_max: 12,
          message: 'No paper total yet.',
          sections: [
            part('PART_I', 'Part I (MCQs)', {
              mark: 0,
              max_mark: 2,
              marked_mark: 0,
              marked_max: 2,
              unmarked: 0,
              unmarked_max: 0,
            }),
            part('PART_II', 'Part II', {
              mark: null,
              max_mark: 10,
              marked_mark: null,
              marked_max: 0,
              unmarked: 1,
              unmarked_max: 10,
            }),
          ],
          subtotal: {
            mark: 0,
            max_mark: 2,
            unmarked_questions: 1,
            unmarked_max: 10,
            summary: '0/2 objective marks · writing unmarked',
          },
        }),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Your paper by part')).toBeInTheDocument()
    expect(screen.getByText('0 / 2')).toBeInTheDocument()
    expect(screen.getByText('Not marked yet')).toBeInTheDocument()
    expect(screen.getByText('No total (out of 12)')).toBeInTheDocument()
    expect(screen.getByTestId('paper-subtotal')).toHaveTextContent(
      '0/2 objective marks · writing unmarked',
    )
    expect(screen.queryByText('0 / 12')).not.toBeInTheDocument()
  })
})
