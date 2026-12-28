import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AttemptDetail } from '@/api/attempts'
import { fakeAttemptServer, mcqAttempt } from '@/test/fakeAttemptServer'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'

import { saveConfig } from './answerSaver'

const defaults = { ...saveConfig }
beforeEach(() => {
  // Retry quickly so a test does not wait seconds for the next attempt.
  saveConfig.retryDelaysMs = [60]
  saveConfig.typeDelayMs = 1200
  saveConfig.requestTimeoutMs = 15000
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

/** Open the quiz for `server`'s attempt, answering from a fresh page load. */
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

const choose = (letter: 'A' | 'B', question: number) =>
  userEvent.click(
    screen.getByRole('radio', { name: new RegExp(`Option ${letter} of ${question}`) }),
  )
const next = () => userEvent.click(screen.getByRole('button', { name: /Next question/ }))
const reviewButton = () => screen.getAllByRole('button', { name: 'Review and submit' })[0]

/** The two failures found by the A0 audit, written first so they fail before the fix. */
describe('regression: a failed save must not lose the answer (audit A0, FR-015)', () => {
  it('resends an answer whose save was dropped, so the submission holds all 3', async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    // The second answer's first save never reaches the server.
    server.plan = (call) =>
      call.question_id === 'q2' && !server.puts.some((p) => p.question_id === 'q2')
        ? 'drop-request'
        : 'ok'
    openQuiz(server)

    await screen.findByText('Question text 1')
    await choose('B', 1)
    await next()
    await screen.findByText('Question text 2')
    await choose('A', 2)
    await next()
    await screen.findByText('Question text 3')
    await choose('B', 3)

    await userEvent.click(reviewButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))

    await waitFor(() => expect(server.submits).toHaveLength(1))
    expect(server.submits[0]).toMatchObject({
      q1: { selected_option_id: 'b' },
      q2: { selected_option_id: 'a' },
      q3: { selected_option_id: 'b' },
    })
  })

  it('recovers when a save reached the server but its reply was lost', async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    // The server stores answer 1, the browser never hears back.
    server.plan = (call) =>
      call.question_id === 'q1' && !server.puts.some((p) => p.question_id === 'q1')
        ? 'drop-reply'
        : 'ok'
    openQuiz(server)

    await screen.findByText('Question text 1')
    await choose('A', 1)
    await next()
    await screen.findByText('Question text 2')
    await choose('B', 2)
    await next()
    await screen.findByText('Question text 3')
    await choose('A', 3)

    await userEvent.click(reviewButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))

    await waitFor(() => expect(server.submits).toHaveLength(1))
    expect(server.submits[0]).toMatchObject({
      q1: { selected_option_id: 'a' },
      q2: { selected_option_id: 'b' },
      q3: { selected_option_id: 'a' },
    })
    expect(screen.queryByText(/changed in another tab/)).not.toBeInTheDocument()
  })

  it('refuses to submit while an answer cannot be saved, and says which one', async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    server.plan = (call) => (call.question_id === 'q2' ? 'unavailable' : 'ok')
    openQuiz(server)

    await screen.findByText('Question text 1')
    await choose('A', 1)
    await next()
    await screen.findByText('Question text 2')
    await choose('A', 2)
    await next()
    await screen.findByText('Question text 3')
    await choose('A', 3)

    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog', { name: 'Some answers are not saved yet' })
    expect(within(dialog).getByText(/Question 2/)).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Submit answers' })).not.toBeInTheDocument()
    expect(server.submitCalls).toBe(0)
    // The answer is still on the page, not thrown away.
    expect(
      screen.getByRole('button', { name: 'Question 2, answered, not saved' }),
    ).toBeInTheDocument()
  })

  it('lets the student move to the next question while a save is still waiting', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    server.plan = (call) => (call.question_id === 'q1' ? 'hang' : 'ok')
    openQuiz(server)

    await screen.findByText('Question text 1')
    await choose('A', 1)
    await next()
    expect(await screen.findByText('Question text 2')).toBeInTheDocument()
    server.release()
    await waitFor(() => expect(server.state.responses.q1?.selected_option_id).toBe('a'))
  })
})

/** Answer questions 1..n (option A) and stop on the last one. */
async function answerAll(count: number, letter: 'A' | 'B' = 'A') {
  for (let q = 1; q <= count; q++) {
    await screen.findByText(`Question text ${q}`)
    await choose(letter, q)
    if (q < count) await next()
  }
}

describe('saved, saving and unsaved are told apart', () => {
  it('marks each question answered and saving, then saved', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    server.plan = () => 'hang'
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    expect(screen.getByRole('button', { name: 'Question 1, answered, saving' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Question 2, not answered' })).toBeInTheDocument()
    expect(screen.getByTestId('question-save-state')).toHaveTextContent('Answered, saving…')
    expect(screen.getByText('Saving…')).toBeInTheDocument()

    server.plan = () => 'ok'
    server.release()
    expect(
      await screen.findByRole('button', { name: 'Question 1, answered, saved' }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('question-save-state')).toHaveTextContent('Answered and saved')
    expect(screen.getByText(/Saved at/)).toBeInTheDocument()
  })

  it('shows an answer that failed to save as not saved, in the header, palette and question', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    server.plan = () => 'drop-request'
    saveConfig.retryDelaysMs = [60000] // no automatic retry during this check
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('B', 1)
    expect(await screen.findByText('1 answer not saved')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Question 1, answered, not saved' }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('question-save-state')).toHaveTextContent('not saved yet')
    expect(screen.queryByText(/Saved at/)).not.toBeInTheDocument()
    // The banner says what to expect and offers a retry.
    expect(
      screen.getByText(/kept on this page and are sent again automatically/),
    ).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: /Option B of 1/ })).toBeChecked()
  })
})

describe('temporary network failure and reconnection', () => {
  it('sends the answer again by itself once the connection is back', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    let offline = true
    server.plan = () => (offline ? 'drop-request' : 'ok')
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    expect(await screen.findByText('1 answer not saved')).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 200)) // a few failed automatic retries
    expect(server.state.responses.q1).toBeUndefined()

    offline = false
    await waitFor(() => expect(server.state.responses.q1?.selected_option_id).toBe('a'))
    expect(await screen.findByText(/Saved at/)).toBeInTheDocument()
    expect(screen.queryByText('1 answer not saved')).not.toBeInTheDocument()
  })

  it('sends at once when the browser reports it is back online', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    let offline = true
    server.plan = () => (offline ? 'drop-request' : 'ok')
    saveConfig.retryDelaysMs = [600000]
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    expect(await screen.findByText('1 answer not saved')).toBeInTheDocument()

    offline = false
    window.dispatchEvent(new Event('online'))
    await waitFor(() => expect(server.state.responses.q1?.selected_option_id).toBe('a'))
  })

  it('unblocks the review dialog when the connection returns and Retry is pressed', async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    let offline = true
    server.plan = (call) => (offline && call.question_id === 'q2' ? 'unavailable' : 'ok')
    saveConfig.retryDelaysMs = [600000]
    openQuiz(server)
    await answerAll(3)
    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog', { name: 'Some answers are not saved yet' })
    expect(within(dialog).getByText(/Question 2/)).toBeInTheDocument()
    expect(server.submitCalls).toBe(0)

    offline = false
    await userEvent.click(within(dialog).getByRole('button', { name: 'Retry saving now' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))
    await waitFor(() => expect(server.submits).toHaveLength(1))
    expect(Object.keys(server.submits[0]).sort()).toEqual(['q1', 'q2', 'q3'])
  })

  it('sends one submit when the button is clicked twice in a row', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    const submit = server.routes()[`POST /attempts/${server.detail().id}/submit`]
    openQuiz(server, {
      // A slow server: the second click lands while the first is still waiting.
      [`POST /attempts/${server.detail().id}/submit`]: (init) =>
        new Promise<Response>((resolve) =>
          setTimeout(() => resolve(submit(init)), 150),
        ) as unknown as Response,
    })
    await answerAll(2)
    await userEvent.click(reviewButton())
    await userEvent.dblClick(await screen.findByRole('button', { name: 'Submit answers' }))
    expect(await screen.findByText('Your answers are being checked')).toBeInTheDocument()
    expect(server.submitCalls).toBe(1)
  })

  it('recovers when the submit reply is lost: the repeat freezes nothing twice', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    server.dropNextSubmitReply = true // the server freezes the attempt, the reply is lost
    openQuiz(server)
    await answerAll(2)
    await userEvent.click(reviewButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Submit answers' }))
    expect(await screen.findByText(/Could not reach the server/)).toBeInTheDocument()
    expect(server.submitCalls).toBe(1)

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Your answers are being checked')).toBeInTheDocument()
    expect(server.submitCalls).toBe(2) // the repeat only read the status ...
    expect(server.submits).toHaveLength(1) // ... and the attempt was frozen once
    expect(Object.keys(server.submits[0]).sort()).toEqual(['q1', 'q2'])
  })

  it('asks before leaving with unsaved answers and keeps them if the student stays', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    server.plan = () => 'unavailable'
    saveConfig.retryDelaysMs = [600000]
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    expect(await screen.findByText('1 answer not saved')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('link', { name: 'Exit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Leave with unsaved answers?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Stay and keep trying' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('radio', { name: /Option A of 1/ })).toBeChecked()
  })

  it('warns the browser before the tab is closed while answers are unsaved', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    let offline = true
    server.plan = () => (offline ? 'unavailable' : 'ok')
    saveConfig.retryDelaysMs = [600000]
    openQuiz(server)
    await screen.findByText('Question text 1')
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(true)
    await choose('A', 1)
    await screen.findByText('1 answer not saved')
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false)

    offline = false
    await userEvent.click(screen.getByRole('button', { name: 'Retry saving now' }))
    await screen.findByText(/Saved at/)
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(true)
  })
})

describe('rapid changes and moving between questions', () => {
  it('ends on the last choice after rapid changes, with no conflict shown', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    await choose('B', 1)
    await choose('A', 1)
    await choose('B', 1)
    await waitFor(() => expect(server.state.responses.q1?.selected_option_id).toBe('b'))
    expect(await screen.findByText(/Saved at/)).toBeInTheDocument()
    expect(server.puts.every((p, i) => p.expected_revision === i)).toBe(true) // each in turn
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('saves a written answer when the student moves on before the typing pause ends', async () => {
    saveConfig.typeDelayMs = 600000 // only moving on can send it
    const base = mcqAttempt(2)
    const attempt: AttemptDetail = {
      ...base,
      questions: [
        {
          question_id: 'q1',
          version: 1,
          type: 'DESCRIPTIVE',
          prompt: 'Question text 1',
          options: null,
          max_mark: 10,
          word_limit: 400,
          marking_mode: 'FEEDBACK_ONLY',
        },
        base.questions[1],
      ],
    }
    const server = fakeAttemptServer(attempt)
    openQuiz(server)
    await screen.findByText('Question text 1')
    await userEvent.type(screen.getByLabelText('Your answer'), 'Sovereignty  belongs to Allah.')
    expect(server.puts).toHaveLength(0) // still waiting for the typing pause
    await next()
    await waitFor(() =>
      expect(server.state.responses.q1?.answer_text).toBe('Sovereignty  belongs to Allah.'),
    )
    await userEvent.click(screen.getByRole('button', { name: /Previous/ }))
    expect(screen.getByLabelText('Your answer')).toHaveValue('Sovereignty  belongs to Allah.')
  })

  it('keeps answers given while an earlier save is still waiting, and sends them in order', async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    server.plan = (call) => (call.question_id === 'q1' ? 'hang' : 'ok')
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    await next()
    await screen.findByText('Question text 2')
    await choose('B', 2)
    await next()
    await screen.findByText('Question text 3')
    await choose('A', 3)
    expect(server.puts.map((p) => p.question_id)).toEqual(['q1']) // the rest wait their turn
    server.release()
    await waitFor(() => expect(server.puts.map((p) => p.question_id)).toEqual(['q1', 'q2', 'q3']))
    await screen.findByText(/Saved at/)
    expect(server.state.responses).toMatchObject({
      q1: { selected_option_id: 'a' },
      q2: { selected_option_id: 'b' },
      q3: { selected_option_id: 'a' },
    })
  })
})

describe('answers changed in another tab or device', () => {
  it("shows an untouched question's newer answer and says so", async () => {
    const server = fakeAttemptServer(mcqAttempt(3))
    openQuiz(server)
    await screen.findByText('Question text 1')
    server.saveElsewhere('q1', { selected_option_id: 'b' }) // another tab, after this page loaded
    await next()
    await screen.findByText('Question text 2')
    await choose('A', 2)
    expect(await screen.findByText(/was updated from another tab or device/)).toBeInTheDocument()
    expect(server.state.responses.q2.selected_option_id).toBe('a')
    await userEvent.click(screen.getByRole('button', { name: 'Previous' }))
    expect(screen.getByRole('radio', { name: /Option B of 1/ })).toBeChecked()
  })

  it('does not overwrite a newer answer: the student keeps either one on purpose', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    openQuiz(server)
    await screen.findByText('Question text 1')
    server.saveElsewhere('q1', { selected_option_id: 'b' })
    await choose('A', 1) // this page still thinks nothing was answered
    const banner = await screen.findByText(/another tab or device saved a different answer first/)
    expect(banner).toHaveTextContent('"Option B of 1"')
    expect(server.state.responses.q1.selected_option_id).toBe('b') // untouched

    await userEvent.click(reviewButton())
    const dialog = await screen.findByRole('dialog', { name: 'Some answers are not saved yet' })
    expect(server.submitCalls).toBe(0)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Replace it with mine' }))
    await waitFor(() => expect(server.state.responses.q1.selected_option_id).toBe('a'))
    expect(await screen.findByRole('button', { name: 'Submit answers' })).toBeInTheDocument()
  })

  it('can take the saved answer instead', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    openQuiz(server)
    await screen.findByText('Question text 1')
    server.saveElsewhere('q1', { selected_option_id: 'b' })
    await choose('A', 1)
    await screen.findByText(/another tab or device saved a different answer first/)
    await userEvent.click(screen.getByRole('button', { name: 'Use the saved answer' }))
    expect(screen.getByRole('radio', { name: /Option B of 1/ })).toBeChecked()
    expect(server.state.responses.q1.selected_option_id).toBe('b')
    expect(screen.queryByText(/another tab or device saved/)).not.toBeInTheDocument()
  })
})

/** A timed attempt with one written question and the given server deadline. */
function writtenAttempt(deadline: string): AttemptDetail {
  const base = mcqAttempt(1, { deadline, time_limit_minutes: 30 })
  const question = {
    ...base.questions[0],
    type: 'DESCRIPTIVE' as const,
    options: null,
    max_mark: 10,
    word_limit: 400,
    marking_mode: 'FEEDBACK_ONLY' as const,
  }
  return { ...base, questions: [question] }
}

describe('the server deadline and what was saved', () => {
  it('tells the student which answers were saved and which were not when time runs out', async () => {
    const attempt = mcqAttempt(2, { deadline: '2026-12-07T10:00:06Z', time_limit_minutes: 1 })
    const server = fakeAttemptServer(attempt)
    // Answer 2 never reaches the server; the server closes the attempt at the deadline.
    server.plan = (call) => (call.question_id === 'q2' ? 'drop-request' : 'ok')
    setTimeout(() => (server.state.status = 'SUBMITTED'), 1600)
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    await next()
    await screen.findByText('Question text 2')
    await choose('B', 2)

    const dialog = await screen.findByRole('dialog', { name: 'Time is up' }, { timeout: 4000 })
    await within(dialog).findByText(/1 of 2 questions have a saved answer/, {}, { timeout: 6000 })
    expect(within(dialog).getByText(/1 answer could not be saved/)).toBeInTheDocument()
    expect(within(dialog).getByText('Question 2')).toBeInTheDocument()
    expect(within(dialog).getByText('No answer was saved for this question.')).toBeInTheDocument()
    // The old promise that everything was kept must not appear.
    expect(screen.queryByText(/Nothing you entered was lost/)).not.toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'See your result' })).toBeEnabled()
    expect(server.state.responses.q2).toBeUndefined() // the deadline was not extended
  }, 15000)

  it('sends typing at once in the last seconds, since the server takes no late save (issue 42)', async () => {
    // 8 s left by the server's clock: no typing pause, so the save is not left waiting.
    const server = fakeAttemptServer(writtenAttempt('2026-12-07T10:00:13Z'))
    openQuiz(server)
    await screen.findByText('Question text 1')
    await userEvent.type(screen.getByLabelText('Your answer'), 'Federal')
    await waitFor(() => expect(server.state.responses.q1?.answer_text).toBe('Federal'), {
      timeout: 1000, // well inside the 1.2 s typing pause used earlier in the attempt
    })
  })

  it('counts down from the server clock, so a device clock an hour off changes nothing (FT-17)', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-07T11:00:05Z')) // one hour ahead of the server
    try {
      openQuiz(fakeAttemptServer(writtenAttempt('2026-12-07T10:30:05Z')))
      expect(await screen.findByLabelText(/^(29:59|30:00) remaining$/)).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps the typing pause while there is time left', async () => {
    const server = fakeAttemptServer(writtenAttempt('2026-12-07T10:30:05Z'))
    openQuiz(server)
    await screen.findByText('Question text 1')
    await userEvent.type(screen.getByLabelText('Your answer'), 'Federal')
    expect(server.puts).toHaveLength(0)
  })

  it('says everything was saved when it was', async () => {
    const attempt = mcqAttempt(2, { deadline: '2026-12-07T10:00:06Z', time_limit_minutes: 1 })
    const server = fakeAttemptServer(attempt)
    setTimeout(() => (server.state.status = 'SUBMITTED'), 1600)
    openQuiz(server)
    await screen.findByText('Question text 1')
    await choose('A', 1)
    const dialog = await screen.findByRole('dialog', { name: 'Time is up' }, { timeout: 4000 })
    await within(dialog).findByText(/1 of 2 questions have a saved answer/, {}, { timeout: 6000 })
    expect(within(dialog).getByText(/Nothing was lost/)).toBeInTheDocument()
  }, 15000)

  it('explains an attempt closed elsewhere and shows the answer that could not be saved', async () => {
    const server = fakeAttemptServer(mcqAttempt(2))
    openQuiz(server)
    await screen.findByText('Question text 1')
    server.state.status = 'SUBMITTED' // submitted from another tab
    await choose('B', 1)
    const dialog = await screen.findByRole('dialog', { name: 'This attempt has closed' })
    await within(dialog).findByText(/0 of 2 questions have a saved answer/)
    expect(within(dialog).getByText(/1 answer could not be saved/)).toBeInTheDocument()
    await userEvent.click(within(dialog).getByText('Show what you had on the page'))
    expect(within(dialog).getByText('"Option B of 1"')).toBeVisible()
  })
})

describe('mock paper hand-in', () => {
  it('does not hand in Part I while its answers are unsaved', async () => {
    const closes: string[] = []
    const base = mcqAttempt(3, {
      mode: 'MOCK_PAPER',
      deadline: '2026-12-07T10:40:00Z',
      time_limit_minutes: 40,
    })
    const section = {
      instructions: [] as string[],
      compulsory: true,
      max_mark: 1,
      minutes: null,
      closes_at: null,
      opens_after: null,
    }
    const attempt: AttemptDetail = {
      ...base,
      paper: {
        title: 'Mock paper',
        instructions: [],
        total_marks: 3,
        total_minutes: 40,
        full_size: false,
        notes: [],
        sections: [
          {
            ...section,
            key: 'PART_I',
            title: 'Part I (MCQs)',
            question_ids: ['q1', 'q2'],
            numbers: ['1 (i)', '1 (ii)'],
            question_count: 2,
            attempt: 2,
            minutes: 10,
            closes_at: '2026-12-07T10:10:00Z',
          },
          {
            ...section,
            key: 'PART_II',
            title: 'Part II',
            question_ids: ['q3'],
            numbers: ['2'],
            question_count: 1,
            attempt: 1,
            opens_after: 'PART_I',
          },
        ],
      },
    }
    const server = fakeAttemptServer(attempt)
    let offline = true
    server.plan = () => (offline ? 'unavailable' : 'ok')
    saveConfig.retryDelaysMs = [600000]
    openQuiz(server, {
      [`POST /attempts/${attempt.id}/sections/PART_I/close`]: () => {
        closes.push('PART_I')
        server.state.revision += 1
        return json({
          attempt_id: attempt.id,
          section_key: 'PART_I',
          closes_at: '2026-12-07T10:01:00Z',
          revision: server.state.revision,
        })
      },
    })
    await screen.findByText(/Question 1 \(i\)/)
    await choose('A', 1)
    await screen.findByText('1 answer not saved')

    await userEvent.click(screen.getByRole('button', { name: /^Hand in Part I/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Some answers are not saved yet' })
    expect(within(dialog).queryByRole('button', { name: 'Hand it in' })).not.toBeInTheDocument()
    expect(closes).toEqual([]) // Part I was not closed over an answer the server lacks

    offline = false
    await userEvent.click(within(dialog).getByRole('button', { name: 'Retry saving now' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Hand it in' }))
    await waitFor(() => expect(closes).toEqual(['PART_I']))
    expect(server.state.responses.q1.selected_option_id).toBe('a') // saved before it closed
  })
})
