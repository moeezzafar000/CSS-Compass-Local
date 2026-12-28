import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AttemptDetail, AttemptQuestion } from '@/api/attempts'
import { fakeAttemptServer, mcqAttempt } from '@/test/fakeAttemptServer'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { saveConfig } from './answerSaver'

/** A1.4 (FR-013, FR-023): live word counter, limits, marking mode and blank submissions. */

const defaults = { ...saveConfig }
beforeEach(() => {
  saveConfig.retryDelaysMs = [60]
  saveConfig.typeDelayMs = 1 // send a typed or pasted answer at once
})
afterEach(() => {
  Object.assign(saveConfig, defaults)
  vi.unstubAllGlobals()
})

const SUBJECT = {
  id: 'a'.repeat(24),
  code: 'PA',
  name: 'Pakistan Affairs',
  group: 'COMPULSORY',
  syllabus_version: '2026',
  available_content_count: 12,
  display_order: 1,
}

function written(
  n: number,
  type: AttemptQuestion['type'],
  word_limit: number | null,
  marking_mode: AttemptQuestion['marking_mode'],
): AttemptQuestion {
  return {
    question_id: `q${n}`,
    version: 1,
    type,
    prompt: `Written question ${n}`,
    options: null,
    max_mark: 10,
    word_limit,
    marking_mode,
  }
}

/** Question 1 descriptive (600), 2 essay (3,000), 3 précis (500), 4 stricter (100), 5 MCQ. */
function attemptWith(over: Partial<AttemptDetail> = {}): AttemptDetail {
  const base = mcqAttempt(5)
  return {
    ...base,
    questions: [
      written(1, 'DESCRIPTIVE', 600, 'FEEDBACK_ONLY'),
      written(2, 'ESSAY', 3000, 'REVIEWER'),
      written(3, 'PRECIS', 500, 'REVIEWER'),
      written(4, 'ANALYTICAL', 100, 'FEEDBACK_ONLY'),
      base.questions[4],
    ],
    ...over,
  }
}

function openQuiz(
  server: ReturnType<typeof fakeAttemptServer>,
  extra: Record<string, (init: RequestInit) => Response> = {},
) {
  const attemptId = server.detail().id
  mockApi({
    'GET /me': () => json(ME),
    'GET /subjects': () => json({ items: [SUBJECT] }),
    'GET /auth/csrf': () => json({ csrf_token: 't' }),
    [`GET /attempts/${attemptId}/results`]: () =>
      json({
        attempt_id: attemptId,
        status: 'EVALUATING',
        evaluation_revision: 1,
        items: [],
        overall_mark: null,
        max_mark: 3,
        message: 'Marking is running.',
        submitted_at: '2026-12-07T10:05:00Z',
        evaluated_at: null,
      }),
    ...server.routes(),
    ...extra,
  })
  renderApp(`/practice/attempts/${attemptId}`)
}

const words = (n: number) => Array(n).fill('word').join(' ')
const box = () => screen.getByLabelText('Your answer')
const next = () => userEvent.click(screen.getByRole('button', { name: /Next question/ }))
const reviewButton = () => screen.getAllByRole('button', { name: 'Review and submit' })[0]
const paste = async (text: string) => {
  await userEvent.click(box())
  await userEvent.paste(text)
}

describe('the live word counter and the limit', () => {
  it('shows the count against the limit and follows every edit', async () => {
    openQuiz(fakeAttemptServer(attemptWith()))
    await screen.findByText('Written question 1')
    expect(screen.getByText(/^0 words of 600/)).toBeInTheDocument()
    await userEvent.type(box(), 'Pakistan,  was\nfounded.')
    expect(screen.getByText(/^3 words of 600/)).toBeInTheDocument()
    await userEvent.type(box(), ' In 1947!')
    expect(screen.getByText(/^5 words of 600/)).toBeInTheDocument()
  })

  it('counts pasted text the way the server does: spaces, line breaks, punctuation', async () => {
    openQuiz(fakeAttemptServer(attemptWith()))
    await screen.findByText('Written question 1')
    await paste('First,   second;\n\nthird\u00a0fourth\t(fifth) \u2014 \u00a0 sixth\r\n')
    expect(screen.getByText(/^7 words of 600/)).toBeInTheDocument()
  })

  it('counts text with no spaces and non-Latin scripts', async () => {
    openQuiz(fakeAttemptServer(attemptWith()))
    await screen.findByText('Written question 1')
    await paste('\u067e\u0627\u06a9\u0633\u062a\u0627\u0646 \u06a9\u0627 \u0642\u06cc\u0627\u0645')
    expect(screen.getByText(/^3 words of 600/)).toBeInTheDocument()
  })

  it.each([
    ['the descriptive maximum', 1, 600, '600 words of 600'],
    ['the essay maximum', 2, 3000, '3,000 words of 3,000'],
    ['the précis maximum', 3, 500, '500 words of 500'],
    ['a stricter question limit', 4, 100, '100 words of 100'],
  ])('allows exactly %s with no complaint', async (_name, question, limit, counter) => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    for (let i = 1; i < question; i++) {
      await next()
      await screen.findByText(`Written question ${i + 1}`)
    }
    await paste(words(limit))
    expect(screen.getByText(new RegExp(`^${counter}`))).toBeInTheDocument()
    expect(box()).not.toHaveAttribute('aria-invalid')
    await waitFor(() =>
      expect(server.state.responses[`q${question}`]?.answer_text).toBe(words(limit)),
    )
  })

  it.each([
    ['601 descriptive words', 1, 601, '1 word over the 600-word limit'],
    ['3,001 essay words', 2, 3001, '1 word over the 3,000-word limit'],
    ['501 précis words', 3, 501, '1 word over the 500-word limit'],
    ['101 words against a limit of 100', 4, 101, '1 word over the 100-word limit'],
  ])('flags %s, keeps the text and does not save it', async (_n, question, count, message) => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    for (let i = 1; i < question; i++) {
      await next()
      await screen.findByText(`Written question ${i + 1}`)
    }
    await paste(words(count))
    expect(await screen.findByText(new RegExp(message))).toBeInTheDocument()
    expect(box()).toHaveAttribute('aria-invalid', 'true')
    // The student's whole text is still in the box.
    expect((box() as HTMLTextAreaElement).value).toBe(words(count))
    await waitFor(() => expect(server.puts.length).toBeGreaterThan(0))
    expect(server.state.responses[`q${question}`]).toBeUndefined() // the server refused it
    expect((box() as HTMLTextAreaElement).value).toBe(words(count))
  })

  it('blocks submitting an over-limit answer, lists it, and clears once it is shortened', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await paste(words(601))
    await waitFor(() => expect(server.puts).toHaveLength(1))
    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/Some answers are not saved yet/)).toBeInTheDocument()
    expect(within(dialog).getByText(/over the 600-word limit/)).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Submit answers' })).toBeNull()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Keep working' }))

    // Delete one word: the answer is within the limit, so it saves and the counter is calm.
    await userEvent.type(box(), '{Backspace}{Backspace}{Backspace}{Backspace}{Backspace}')
    expect(screen.getByText(/^600 words of 600/)).toBeInTheDocument()
    await waitFor(() => expect(server.state.responses.q1?.answer_text).toBe(words(600)))
    expect(box()).not.toHaveAttribute('aria-invalid')
    await userEvent.click(reviewButton())
    expect(await screen.findByRole('button', { name: 'Submit answers' })).toBeInTheDocument()
  })

  it('does not call whitespace an answer', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await paste('  \n\t \u00a0 ')
    expect(screen.getByText(/^0 words of 600/)).toBeInTheDocument()
    expect(screen.getByText('Not answered')).toBeInTheDocument()
  })
})

describe('how each question is marked, before submission', () => {
  it.each([
    [1, /Feedback only: you get concept feedback and writing checks, but no automatic mark/],
    [2, /Reviewer assessed: you get length and layout checks, but no automatic mark/],
    [3, /Reviewer assessed: you get length and layout checks, but no automatic mark/],
    [5, /Marked automatically against the answer key/],
  ])('shows the mode of question %i', async (question, text) => {
    openQuiz(fakeAttemptServer(attemptWith()))
    await screen.findByText('Written question 1')
    for (let i = 1; i < question; i++) {
      await next()
      await screen.findByText(i + 1 === 5 ? 'Question text 5' : `Written question ${i + 1}`)
    }
    expect(screen.getByText(text)).toBeInTheDocument()
  })
})

describe('a practice attempt with nothing answered (FR-023)', () => {
  it('says so in the review and does not let it be submitted', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/You have not answered any question yet/)).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Submit answers' })).toBeDisabled()
    expect(server.submitCalls).toBe(0)
  })

  it('treats whitespace-only text as nothing answered', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await paste('   \n  ')
    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Submit answers' })).toBeDisabled()
    expect(server.submitCalls).toBe(0)
  })

  it('submits as soon as one question is answered', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await paste('A real answer.')
    await waitFor(() => expect(server.state.responses.q1?.answer_text).toBe('A real answer.'))
    await userEvent.click(reviewButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))
    await waitFor(() => expect(server.submitCalls).toBe(1))
  })

  it('shows the server refusal and keeps every answer if the server says blank', async () => {
    const server = fakeAttemptServer(attemptWith())
    openQuiz(server, {
      [`POST /attempts/${server.detail().id}/submit`]: () =>
        apiError(422, 'VALIDATION_FAILED', 'Answer at least one question before you submit.', {
          fields: [{ path: 'answers', issue: 'blank_submission' }],
        }),
    })
    await screen.findByText('Written question 1')
    await paste('Kept text.')
    await waitFor(() => expect(server.state.responses.q1?.answer_text).toBe('Kept text.'))
    await userEvent.click(reviewButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))
    expect(await screen.findByText(/Answer at least one question before you submit/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Keep working' }))
    expect((box() as HTMLTextAreaElement).value).toBe('Kept text.')
  })
})

describe('a mock paper with skipped questions', () => {
  const paperAttempt = (): AttemptDetail => ({
    ...attemptWith({ mode: 'MOCK_PAPER' }),
  })

  it('may be handed in with nothing answered, and says every question is recorded as skipped', async () => {
    const server = fakeAttemptServer(paperAttempt())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/recorded as skipped/)).toBeInTheDocument()
    const submit = within(dialog).getByRole('button', { name: 'Submit answers' })
    expect(submit).toBeEnabled()
    await userEvent.click(submit)
    await waitFor(() => expect(server.submitCalls).toBe(1))
    expect(server.state.status).toBe('SUBMITTED')
  })

  it('still enforces the word limit on a mock paper answer', async () => {
    const server = fakeAttemptServer(paperAttempt())
    openQuiz(server)
    await screen.findByText('Written question 1')
    await paste(words(601))
    expect(await screen.findByText(/1 word over the 600-word limit/)).toBeInTheDocument()
    await waitFor(() => expect(server.puts).toHaveLength(1))
    expect(server.state.responses.q1).toBeUndefined()
  })
})
