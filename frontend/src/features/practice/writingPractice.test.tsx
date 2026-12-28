import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { json, ME, mockApi, renderApp } from '@/test/renderApp'

import { markingNote } from './markingNote'

afterEach(() => vi.unstubAllGlobals())

const SUBJECT_ID = 'a'.repeat(24)
const ITEM = {
  question_id: 'c'.repeat(24),
  subject_id: SUBJECT_ID,
  prompt: 'Discuss the main stages of constitutional development in Pakistan.',
  label: 'Based on Pakistan Affairs 2016, Q2',
  year: 2016,
  question_no: 2,
  paper_url: 'https://www.fpsc.gov.pk/papers/pa-2016.pdf',
  paper_kind: 'FPSC',
  word_limit: 600,
  notice:
    'Written by the project (by an AI, not checked by a subject expert). AI scoring is formative.',
}
const ATTEMPT = {
  id: 'b'.repeat(24),
  mode: 'QUESTION_BANK',
  subject_id: SUBJECT_ID,
  topic_ids: [],
  status: 'IN_PROGRESS',
  started_at: '2026-12-28T10:00:00Z',
  deadline: null,
  time_limit_minutes: null,
  revision: 0,
  questions: [
    {
      question_id: ITEM.question_id,
      version: 1,
      type: 'DESCRIPTIVE',
      prompt: ITEM.prompt,
      options: null,
      max_mark: 20,
      word_limit: 600,
      marking_mode: 'AI_ESTIMATE',
    },
  ],
  responses: [],
  server_time: '2026-12-28T10:00:05Z',
  submitted_at: null,
  submission_reason: null,
}

describe('writing practice', () => {
  it('explains AI estimates, links the paper and starts one question', async () => {
    const fetchMock = mockApi({
      'GET /me': () => json(ME),
      'GET /subjects': () => json({ items: [] }),
      'GET /practice/writing?page=1&page_size=10': () =>
        json({ items: [ITEM], page: 1, page_size: 10, total: 1 }),
      'GET /auth/csrf': () => json({ csrf_token: 't' }),
      'POST /attempts': () => json(ATTEMPT, 201),
      [`GET /attempts/${ATTEMPT.id}`]: () => json(ATTEMPT),
    })
    renderApp('/practice/writing')
    expect(await screen.findByText('AI practice marks')).toBeInTheDocument()
    expect(await screen.findByText(ITEM.label)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Original paper/ })).toHaveAttribute(
      'href',
      ITEM.paper_url,
    )
    await userEvent.click(screen.getByRole('button', { name: 'Write an answer' }))
    expect(await screen.findByText(/AI practice marks reflect/)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({
      mode: 'QUESTION_BANK',
      subject_id: SUBJECT_ID,
      question_ids: [ITEM.question_id],
    })
  })

  it('describes AI scoring before submission', () => {
    expect(markingNote({ type: 'DESCRIPTIVE', marking_mode: 'AI_ESTIMATE' })).toMatch(
      /AI practice marks/,
    )
  })
})
