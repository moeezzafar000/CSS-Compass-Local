import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { AttemptDetail } from '@/api/attempts'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { formatClock } from './useCountdown'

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
const subjects = () => json({ items: [SUBJECT] })
const topics = () => json({ items: [] })

const ATTEMPT: AttemptDetail = {
  id: 'b'.repeat(24),
  mode: 'QUESTION_BANK',
  subject_id: SUBJECT.id,
  topic_ids: [],
  status: 'IN_PROGRESS',
  started_at: '2026-12-07T10:00:00Z',
  deadline: null,
  time_limit_minutes: null,
  revision: 0,
  questions: [
    {
      question_id: 'q1',
      version: 1,
      type: 'MCQ',
      prompt: 'Which law served as the interim constitution?',
      options: [
        { id: 'o1', text: 'Act of 1935' },
        { id: 'o2', text: 'Act of 1947' },
      ],
      max_mark: 1,
      word_limit: null,
      marking_mode: 'AUTOMATIC',
    },
    {
      question_id: 'q2',
      version: 1,
      type: 'MCQ',
      prompt: 'Second question',
      options: [{ id: 'p1', text: 'Only option' }],
      max_mark: 1,
      word_limit: null,
      marking_mode: 'AUTOMATIC',
    },
  ],
  responses: [],
  server_time: '2026-12-07T10:00:05Z',
  submitted_at: null,
  submission_reason: null,
}
const URL = `GET /attempts/${ATTEMPT.id}`
const RESULTS = `GET /attempts/${ATTEMPT.id}/results`

function results(over: Record<string, unknown> = {}) {
  return {
    attempt_id: ATTEMPT.id,
    status: 'COMPLETED',
    evaluation_revision: 1,
    items: [],
    overall_mark: null,
    max_mark: 2,
    message: '',
    submitted_at: '2026-12-07T10:05:00Z',
    evaluated_at: null,
    ...over,
  }
}

describe('formatClock', () => {
  it('formats minutes and hours', () => {
    expect(formatClock(2538)).toBe('42:18')
    expect(formatClock(3725)).toBe('1:02:05')
  })
})

describe('practice setup', () => {
  it('starts an attempt with the chosen subject and opens it', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${SUBJECT.id}`]: topics,
      'POST /auth/csrf': () => json({}),
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      'POST /attempts': () => json({ ...ATTEMPT, questions: ATTEMPT.questions }, 201),
      [URL]: () => json(ATTEMPT),
    })
    renderApp('/practice')
    await userEvent.click(await screen.findByRole('radio', { name: /Pakistan Affairs/ }))
    await userEvent.click(screen.getByRole('radio', { name: /^Timed/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Start practice' }))
    expect(await screen.findByText(ATTEMPT.questions[0].prompt)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({
      mode: 'QUESTION_BANK',
      subject_id: SUBJECT.id,
      timed: true,
      question_count: 10,
    })
  })

  it('says how each question type is marked before the student starts (FR-047)', async () => {
    mockApi({ 'GET /me': me, 'GET /subjects': subjects })
    renderApp('/practice')
    expect(await screen.findByText('How answers are marked')).toBeInTheDocument()
    expect(screen.getByText('Essay and précis').nextSibling).toHaveTextContent(
      /Reviewer assessed: .* no automatic mark/,
    )
    expect(
      screen.getByText('Descriptive, analytical and comprehension').nextSibling,
    ).toHaveTextContent(/AI practice marks/)
  })

  it('starts topic practice for every topic named in the link (from a lecture or a suggestion)', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${SUBJECT.id}`]: topics,
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      'POST /attempts': () => json({ ...ATTEMPT, mode: 'TOPIC' }, 201),
      [URL]: () => json(ATTEMPT),
    })
    renderApp(`/practice?subject=${SUBJECT.id}&topic=t1&topic=t2&topic=t1`)
    await userEvent.click(await screen.findByRole('button', { name: 'Start practice' }))
    await screen.findByText(ATTEMPT.questions[0].prompt)
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({
      mode: 'TOPIC',
      subject_id: SUBJECT.id,
      topic_ids: ['t1', 't2'],
    })
  })

  it('points to the open attempt on a 409', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${SUBJECT.id}`]: topics,
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      'POST /attempts': () => apiError(409, 'ATTEMPT_ACTIVE', 'You already have an open attempt.'),
    })
    renderApp('/practice')
    await userEvent.click(await screen.findByRole('radio', { name: /Pakistan Affairs/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Start practice' }))
    expect(await screen.findByText(/already have an open attempt/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Find your open attempt' })).toBeInTheDocument()
  })
})

describe('quiz', () => {
  it('asks for one number on a numeric short question and flags anything else (D52)', async () => {
    const numeric: AttemptDetail = {
      ...ATTEMPT,
      questions: [
        {
          question_id: 'n1',
          version: 1,
          type: 'SHORT',
          prompt: 'Give pi to two decimal places.',
          options: null,
          max_mark: 1,
          word_limit: null,
          marking_mode: 'AUTOMATIC',
          numeric: true,
        },
      ],
    }
    mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      [URL]: () => json(numeric),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    const box = await screen.findByLabelText('Your answer')
    expect(box).toHaveAttribute('inputmode', 'decimal')
    expect(screen.getByText(/Enter one number, such as 3.14/)).toBeInTheDocument()
    await userEvent.type(box, '3 cm')
    expect(box).toHaveAttribute('aria-invalid', 'true')
    await userEvent.clear(box)
    await userEvent.type(box, '3.14')
    expect(box).not.toHaveAttribute('aria-invalid', 'true')
  })

  it('saves each choice with the expected revision, then submits after confirming', async () => {
    const saves: unknown[] = []
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      [URL]: () => json(ATTEMPT),
      [RESULTS]: () => json(results({ status: 'EVALUATING', message: 'Marking is running.' })),
      [`PUT /attempts/${ATTEMPT.id}/responses/q1`]: (init) => {
        saves.push(JSON.parse(init.body as string))
        return json({
          attempt_id: ATTEMPT.id,
          question_id: 'q1',
          revision: 1,
          saved: true,
          saved_at: '2026-12-07T10:00:09Z',
        })
      },
      ['POST /attempts/' + ATTEMPT.id + '/submit']: () =>
        json({ attempt_id: ATTEMPT.id, status: 'SUBMITTED', submission_reason: 'MANUAL' }, 202),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    await userEvent.click(await screen.findByRole('radio', { name: /Act of 1947/ }))
    await waitFor(() => expect(saves).toEqual([{ selected_option_id: 'o2', expected_revision: 0 }]))
    expect(await screen.findByText(/Saved at/)).toBeInTheDocument()

    await userEvent.click(screen.getAllByRole('button', { name: 'Review and submit' })[0])
    expect(await screen.findByText(/answered 1 of 2 questions/)).toBeInTheDocument()
    expect(screen.getByText(/1 you have not answered will earn no credit/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Submit answers' }))
    expect(await screen.findByText('Your answers are being checked')).toBeInTheDocument()
    expect(screen.queryByText(/ \/ /)).not.toBeInTheDocument()
  })

  it('shows time up when the server clock says time has run out', async () => {
    const timed = { ...ATTEMPT, deadline: ATTEMPT.server_time, time_limit_minutes: 1 }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: [
        () => json(timed),
        () => json({ ...timed, status: 'SUBMITTED', submission_reason: 'DEADLINE' }),
      ],
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Time is up')).toBeInTheDocument()
    const button = await screen.findByRole('button', { name: 'See your result' })
    await waitFor(() => expect(button).toBeEnabled())
  })
})

describe('outcome and history', () => {
  it('shows a failed check without any mark', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'EVALUATION_FAILED' }),
      [RESULTS]: () => json(results({ status: 'EVALUATION_FAILED' })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('We could not check this attempt')).toBeInTheDocument()
    expect(screen.getByText(/No mark has been given yet/)).toBeInTheDocument()
  })

  it('shows the marks and the per-question MCQ review', async () => {
    const item = {
      question_id: 'q1',
      type: 'MCQ',
      method: 'KEY_MATCH',
      item_status: 'MARKED',
      mark: 0,
      max_mark: 1,
      feedback: [],
      prompt: 'Which law served as the interim constitution?',
      options: ATTEMPT.questions[0].options,
      selected_option_id: 'o2',
      answer_text: null,
      correct_option_id: 'o1',
      accepted_answers: null,
      model_answer: null,
      concepts: [],
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED' }),
      [RESULTS]: () => json(results({ items: [item], overall_mark: 0, max_mark: 1 })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Your result')).toBeInTheDocument()
    expect(screen.getByText('0 / 1', { selector: 'p.font-serif' })).toBeInTheDocument()
    expect(screen.getByText('Correct')).toBeInTheDocument()
    expect(screen.getByText('Your answer')).toBeInTheDocument()
  })

  it('shows an MCQ explanation with the marked results, and nothing when none was written', async () => {
    const mcq = {
      question_id: 'q1',
      type: 'MCQ',
      method: 'KEY_MATCH',
      item_status: 'MARKED',
      mark: 0,
      max_mark: 1,
      feedback: [],
      prompt: 'Which law served as the interim constitution?',
      options: ATTEMPT.questions[0].options,
      selected_option_id: 'o2',
      answer_text: null,
      correct_option_id: 'o1',
      accepted_answers: null,
      model_answer: null,
      concepts: [],
    }
    const second = { ...mcq, question_id: 'q2', prompt: 'Second question' }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED' }),
      [RESULTS]: () =>
        json(
          results({
            items: [{ ...mcq, explanation: 'The 1935 Act stayed in force until 1956.' }, second],
            overall_mark: 0,
            max_mark: 2,
          }),
        ),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText(/The 1935 Act stayed in force until 1956\./)).toBeVisible()
    expect(screen.getAllByText('Explanation:')).toHaveLength(1)
  })

  it('shows an unmatched short answer as needing review, without exposing private answer variants', async () => {
    const item = {
      question_id: 'q1',
      type: 'SHORT',
      method: 'RULE_CHECK',
      item_status: 'NEEDS_REVIEW',
      mark: null,
      max_mark: 2,
      feedback: ['Not marked automatically. Your answer is not counted as zero.'],
      prompt: 'Who was the first Governor-General of Pakistan?',
      options: null,
      selected_option_id: null,
      answer_text: 'M. A. Jinnah',
      correct_option_id: null,
      accepted_answers: ['Muhammad Ali Jinnah', 'Quaid-e-Azam'],
      model_answer: null,
      concepts: [],
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [RESULTS]: () => json(results({ status: 'COMPLETED_PARTIAL', items: [item] })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Needs review')).toBeInTheDocument()
    expect(screen.getByText('M. A. Jinnah')).toBeInTheDocument()
    expect(screen.queryByText(/Quaid-e-Azam/)).not.toBeInTheDocument()
    expect(screen.queryByText('0 / 2')).not.toBeInTheDocument()
  })

  it('keeps the numeric key private after submission', async () => {
    const item = {
      question_id: 'q1',
      type: 'SHORT',
      method: 'RULE_CHECK',
      item_status: 'MARKED',
      mark: 2,
      max_mark: 2,
      feedback: ['Within the declared tolerance (± 0.01) of an accepted value.'],
      prompt: 'Give pi to four decimal places.',
      options: null,
      selected_option_id: null,
      answer_text: '3.14',
      correct_option_id: null,
      accepted_answers: ['3.1416'],
      tolerance: 0.01,
      model_answer: null,
      concepts: [],
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED' }),
      [RESULTS]: () => json(results({ items: [item], overall_mark: 2, max_mark: 2 })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('3.14')).toBeVisible()
    expect(screen.queryByText(/3\.1416/)).not.toBeInTheDocument()
    expect(screen.getByText(/Within the declared tolerance/)).toBeInTheDocument()
  })

  it('shows written-answer evidence, gaps and the writing check, never a mark', async () => {
    const answer =
      '📚 The Resolution set out principles.\r\nSovereignty belongs to Allah.\nIt later joined the constitution.'
    const start = Array.from(answer.slice(0, answer.indexOf('Sovereignty'))).length
    const item = {
      question_id: 'q1',
      type: 'DESCRIPTIVE',
      method: 'SEMANTIC_FEEDBACK',
      item_status: 'FEEDBACK_READY',
      mark: null,
      max_mark: 20,
      coverage_index: null,
      index_status: 'VALIDATION_PENDING',
      feedback: ['1 of 2 key points detected, 0 uncertain, 1 not detected.'],
      prompt: 'Explain the Objectives Resolution.',
      options: null,
      selected_option_id: null,
      answer_text: answer,
      correct_option_id: null,
      accepted_answers: null,
      passages: [
        {
          start,
          end: start + 'Sovereignty belongs to Allah.'.length,
          quote: 'Sovereignty belongs to Allah.',
          heading: 'Relevant passage',
          advice: 'Add a supporting example.',
        },
      ],
      next_step: 'Add a supporting example.',
      model_answer: 'A model answer.',
      concepts: [
        {
          id: 'c1',
          status: 'detected',
          start,
          end: start + 'Sovereignty belongs to Allah.'.length,
          description: 'Sovereignty and the Resolution',
          caution: false,
          resource_links: [],
        },
        {
          id: 'c2',
          status: 'not_detected',
          start: null,
          end: null,
          description: 'Rights of minorities',
          caution: false,
          resource_links: [{ id: 'r'.repeat(24), title: 'Minority rights notes', type: 'NOTE' }],
        },
      ],
      gaps: [
        {
          concept_id: 'c2',
          description: 'Rights of minorities',
          status: 'not_detected',
          message: 'Not detected by the matcher.',
          resource_links: [{ id: 'r'.repeat(24), title: 'Minority rights notes', type: 'NOTE' }],
          no_resource_available: false,
        },
      ],
      resource_links: [{ id: 'r'.repeat(24), title: 'Minority rights notes', type: 'NOTE' }],
      assessment: { evaluation_status: 'EVALUATED', reasons: [], guidance: null, versions: null },
      writing_check: {
        version: 'writing-r1',
        kind: 'ANSWER',
        word_count: 14,
        word_limit: 400,
        checks: [
          {
            id: 'length',
            label: 'Length',
            value: '14 of 400 words',
            status: 'advise',
            detail: 'Well under the limit.',
          },
        ],
        outline: ['Open with a direct answer.'],
        method: 'Counts only.',
      },
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [RESULTS]: () => json(results({ status: 'COMPLETED_PARTIAL', items: [item] })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText(/What to improve next/)).toBeInTheDocument()
    expect(screen.getByText('Concept feedback')).toBeInTheDocument()
    expect(screen.queryByText(/\/ 20/)).not.toBeInTheDocument()
    expect(screen.getByTestId('evidence-mark')).toHaveTextContent('Sovereignty belongs to Allah.')
    expect(screen.getByText(/Add a supporting example/)).toBeVisible()
    expect(screen.queryByText(/A model answer/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Read · Minority rights notes/ })).toHaveAttribute(
      'href',
      `/study/materials/${'r'.repeat(24)}`,
    )
    await userEvent.click(screen.getByRole('tab', { name: 'Writing check' }))
    expect(screen.getByText('14 of 400 words')).toBeInTheDocument()
    expect(screen.getByText('Open with a direct answer.')).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'How this was assessed' })).not.toBeInTheDocument()
    expect(screen.queryByText(/Method:|Checker version|Rubric version/)).not.toBeInTheDocument()
  })

  it('keeps the MCQ mark and hides written feedback diagnostics (A1.10)', async () => {
    const mcq = {
      question_id: 'q1',
      type: 'MCQ',
      method: 'KEY_MATCH',
      item_status: 'MARKED',
      mark: 1,
      max_mark: 1,
      feedback: ['Correct.'],
      prompt: 'Which law served as the interim constitution?',
      options: ATTEMPT.questions[0].options,
      selected_option_id: 'o1',
      answer_text: null,
      correct_option_id: 'o1',
      accepted_answers: null,
      model_answer: null,
      concepts: [],
    }
    const written = {
      question_id: 'q2',
      type: 'DESCRIPTIVE',
      method: 'SEMANTIC_FEEDBACK',
      item_status: 'FEEDBACK_UNAVAILABLE',
      mark: null,
      max_mark: 20,
      coverage_index: null,
      index_status: 'NOT_SUPPORTED',
      feedback: ['Written feedback could not be produced: the feedback model failed.'],
      prompt: 'Explain the Objectives Resolution.',
      options: null,
      selected_option_id: null,
      answer_text: 'My written answer.',
      correct_option_id: null,
      accepted_answers: null,
      model_answer: null,
      concepts: [],
      assessment: {
        evaluation_status: null,
        reasons: [{ code: 'model_failed', detail: 'The feedback model failed.' }],
        guidance: null,
        versions: null,
      },
    }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [RESULTS]: () =>
        json(results({ status: 'COMPLETED_PARTIAL', items: [mcq, written], max_mark: 21 })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('Written feedback unavailable')).toBeInTheDocument()
    expect(screen.queryByText(/the feedback model failed/)).not.toBeInTheDocument()
    expect(
      screen.getByText(/Your answer is saved. You can request a review below/),
    ).toBeInTheDocument()
    expect(screen.getByText('1 / 1')).toBeInTheDocument()
    expect(screen.getByText('Feedback unavailable')).toBeInTheDocument()
    expect(screen.queryByText(/\/ 20/)).not.toBeInTheDocument()
    expect(screen.getByText('No total yet')).toBeInTheDocument()
  })

  it('shows no total when marking is partial', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [URL]: () => json({ ...ATTEMPT, status: 'COMPLETED_PARTIAL' }),
      [RESULTS]: () => json(results({ status: 'COMPLETED_PARTIAL' })),
    })
    renderApp(`/practice/attempts/${ATTEMPT.id}`)
    expect(await screen.findByText('No total yet')).toBeInTheDocument()
  })

  it('lists attempts and never shows 0 for an unmarked one', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      'GET /me/attempts?page=1&page_size=20': () =>
        json({
          items: [
            {
              id: ATTEMPT.id,
              mode: 'QUESTION_BANK',
              subject_id: SUBJECT.id,
              status: 'SUBMITTED',
              started_at: '2026-12-07T10:00:00Z',
              submitted_at: null,
              deadline: null,
              question_count: 2,
              overall_mark: null,
              max_mark: 2,
            },
          ],
          page: 1,
          page_size: 20,
          total: 1,
        }),
    })
    renderApp('/practice/history')
    expect(await screen.findByText('Not marked')).toBeInTheDocument()
    expect(screen.getByText(/Pakistan Affairs/)).toBeInTheDocument()
  })
})

it('keeps review flags for the same attempt on a tab reload', async () => {
  mockApi({ 'GET /me': me, 'GET /subjects': subjects, [URL]: () => json(ATTEMPT) })
  const path = '/practice/attempts/' + ATTEMPT.id
  const view = renderApp(path)
  await userEvent.click(await screen.findByRole('button', { name: 'Flag for review' }))
  view.unmount()
  renderApp(path)
  await userEvent.click(await screen.findByRole('button', { name: 'Remove flag' }))
  expect(sessionStorage.getItem('aspirant:flags:' + ATTEMPT.id)).toBeNull()
})
