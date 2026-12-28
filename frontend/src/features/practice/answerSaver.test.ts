import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AttemptDetail, ResponseBody } from '@/api/attempts'
import { ApiError } from '@/api/client'

import { AnswerSaver, saveConfig, type Answer, type SaverApi } from './answerSaver'

type Plan = 'ok' | 'drop-request' | 'drop-reply' | 'hang' | { status: number; code: string }

/** The server rules the saver relies on: one revision per attempt, 409 on a stale one. */
function fakeApi() {
  const server = {
    revision: 0,
    status: 'IN_PROGRESS' as AttemptDetail['status'],
    answers: {} as Record<
      string,
      { selected_option_id: string | null; answer_text: string | null }
    >,
  }
  const calls: { id: string; body: ResponseBody }[] = []
  let loads = 0
  const control = {
    plan: (() => 'ok') as (id: string, n: number) => Plan,
    server,
    calls,
    get loads() {
      return loads
    },
    elsewhere(id: string, option: string) {
      server.answers[id] = { selected_option_id: option, answer_text: null }
      server.revision += 1
    },
  }
  const api: SaverApi = {
    async save(_attempt, id, body) {
      const n = calls.filter((c) => c.id === id).length
      calls.push({ id, body })
      const plan = control.plan(id, n)
      if (plan === 'drop-request') throw new TypeError('Failed to fetch')
      if (plan === 'hang') return new Promise(() => undefined)
      if (typeof plan === 'object') throw new ApiError(plan.status, plan.code, { code: plan.code })
      if (server.status !== 'IN_PROGRESS')
        throw new ApiError(409, 'closed', { code: 'ATTEMPT_CLOSED' })
      if (body.expected_revision !== server.revision)
        throw new ApiError(409, 'stale', { code: 'REVISION_CONFLICT' })
      server.answers[id] = {
        selected_option_id: 'selected_option_id' in body ? body.selected_option_id : null,
        answer_text: 'answer_text' in body ? body.answer_text : null,
      }
      server.revision += 1
      if (plan === 'drop-reply') throw new TypeError('Failed to fetch')
      return { revision: server.revision, saved_at: '2026-12-07T10:00:09Z' }
    },
    async load() {
      loads += 1
      return {
        status: server.status,
        revision: server.revision,
        responses: Object.entries(server.answers).map(([question_id, a]) => ({
          question_id,
          selected_option_id: a.selected_option_id,
          answer_text: a.answer_text,
          saved_at: '2026-12-07T10:00:09Z',
        })),
      } as AttemptDetail
    },
  }
  return Object.assign(control, { api })
}

const IDS = ['q1', 'q2', 'q3']
const KINDS = { q1: 'MCQ', q2: 'MCQ', q3: 'TEXT' } as const
const pick = (option: string): Answer => ({ option, text: '' })

function makeSaver(fake: ReturnType<typeof fakeApi>, initial: Record<string, Answer> = {}) {
  const saver = new AnswerSaver('att', IDS, KINDS, initial, 0, fake.api)
  saver.start()
  return saver
}

const status = (saver: AnswerSaver, id: string) => saver.getSnapshot().status[id]

beforeEach(() => {
  vi.useFakeTimers()
  saveConfig.retryDelaysMs = [1000, 2000, 4000]
  saveConfig.requestTimeoutMs = 15000
})
afterEach(() => vi.useRealTimers())

describe('AnswerSaver', () => {
  it('keeps a failed answer, shows it as unsaved, and resends it with backoff', async () => {
    const fake = fakeApi()
    fake.plan = (_id, n) => (n < 2 ? 'drop-request' : 'ok')
    const saver = makeSaver(fake)

    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('unsaved')
    expect(saver.getSnapshot().answers.q1.option).toBe('a')
    expect(saver.getSnapshot().trouble).toBe('network')
    expect(fake.calls).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(1000) // first retry, fails again
    expect(fake.calls).toHaveLength(2)
    expect(status(saver, 'q1')).toBe('unsaved')
    await vi.advanceTimersByTimeAsync(1999)
    expect(fake.calls).toHaveLength(2) // second delay is 2 s, not 1 s
    await vi.advanceTimersByTimeAsync(1)
    expect(fake.calls).toHaveLength(3)
    expect(status(saver, 'q1')).toBe('saved')
    expect(fake.server.answers.q1.selected_option_id).toBe('a')
    expect(saver.getSnapshot().trouble).toBeNull()
  })

  it('sends again at once when the browser comes back online', async () => {
    const fake = fakeApi()
    let offline = true
    fake.plan = () => (offline ? 'drop-request' : 'ok')
    const saver = makeSaver(fake)
    saver.set('q1', pick('b'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('unsaved')

    offline = false
    window.dispatchEvent(new Event('online'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('saved')
  })

  it('treats a lost reply as saved: the 409 is read, not shown, and nothing is overwritten', async () => {
    const fake = fakeApi()
    fake.plan = (id, n) => (id === 'q1' && n === 0 ? 'drop-reply' : 'ok')
    const saver = makeSaver(fake)

    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('unsaved') // the page cannot know yet
    expect(fake.server.revision).toBe(1) // but the server has it

    saver.set('q2', pick('b'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('saved')
    expect(status(saver, 'q2')).toBe('saved')
    expect(fake.loads).toBe(1)
    expect(fake.server.answers).toMatchObject({
      q1: { selected_option_id: 'a' },
      q2: { selected_option_id: 'b' },
    })
    expect(fake.server.revision).toBe(2)
  })

  it('sends only the latest of rapid changes and ends on that value', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    saver.set('q1', pick('a'))
    saver.set('q1', pick('b'))
    saver.set('q1', pick('a'))
    saver.set('q1', pick('b'))
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.server.answers.q1.selected_option_id).toBe('b')
    expect(fake.calls.length).toBeLessThanOrEqual(2)
    expect(status(saver, 'q1')).toBe('saved')
  })

  it('still ends on the right value when the answer changes during a save', async () => {
    const fake = fakeApi()
    let release: () => void = () => undefined
    const gate = new Promise<void>((resolve) => (release = resolve))
    const real = fake.api.save
    let first = true
    fake.api.save = async (...args) => {
      if (first) {
        first = false
        await gate
      }
      return real(...args)
    }
    const saver = makeSaver(fake)
    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('saving')
    saver.set('q1', pick('b')) // changed while the first save is out
    release()
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.server.answers.q1.selected_option_id).toBe('b')
    expect(status(saver, 'q1')).toBe('saved')
  })

  it('resolves an unknown outcome even when the student changes back', async () => {
    const fake = fakeApi()
    fake.plan = (id, n) => (id === 'q1' && n === 0 ? 'drop-reply' : 'ok')
    const saver = makeSaver(fake)
    saver.set('q1', pick('b')) // stored by the server, reply lost
    await vi.advanceTimersByTimeAsync(0)
    saver.set('q1', { option: null, text: '' }) // student clears it: page now equals the old state
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.server.answers.q1.selected_option_id).toBeNull()
    expect(status(saver, 'q1')).toBe('saved')
  })

  it("shows another tab's newer answer to a question the student has not touched", async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    fake.elsewhere('q1', 'b') // another tab
    saver.set('q2', pick('a')) // stale revision: 409
    await vi.advanceTimersByTimeAsync(0)
    const snap = saver.getSnapshot()
    expect(snap.answers.q1.option).toBe('b')
    expect(snap.notices.map((n) => n.question_id)).toEqual(['q1'])
    expect(snap.status).toMatchObject({ q1: 'saved', q2: 'saved' })
    expect(fake.server.answers.q2.selected_option_id).toBe('a')
  })

  it('never overwrites a newer answer from another tab: the student chooses', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    fake.elsewhere('q1', 'b')
    saver.set('q1', pick('a')) // the student's stale-page answer
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('conflict')
    expect(saver.getSnapshot().server.q1.option).toBe('b')
    expect(fake.server.answers.q1.selected_option_id).toBe('b') // untouched
    expect(saver.unresolved()).toEqual(['q1'])
    const sends = fake.calls.length
    await vi.advanceTimersByTimeAsync(60000)
    expect(fake.calls.length).toBe(sends) // and no silent retry overwrites it

    saver.keepMyAnswer('q1')
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.server.answers.q1.selected_option_id).toBe('a')
    expect(status(saver, 'q1')).toBe('saved')
  })

  it("can take the other tab's answer instead", async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    fake.elsewhere('q1', 'b')
    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(0)
    saver.useSavedAnswer('q1')
    expect(saver.getSnapshot().answers.q1.option).toBe('b')
    expect(status(saver, 'q1')).toBe('saved')
    expect(fake.server.answers.q1.selected_option_id).toBe('b')
  })

  it('keeps unsaved answers and stops sending once the server has closed the attempt', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    fake.server.status = 'SUBMITTED'
    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(0)
    const snap = saver.getSnapshot()
    expect(snap.closed).toBe(true)
    expect(snap.answers.q1.option).toBe('a') // still on the page
    expect(snap.status.q1).toBe('unsaved')
    const sends = fake.calls.length
    saver.set('q2', pick('a'))
    await vi.advanceTimersByTimeAsync(60000)
    expect(fake.calls.length).toBe(sends)
  })

  it('does not retry an answer the server refused for good, until it is edited', async () => {
    const fake = fakeApi()
    fake.plan = (_id, n) => (n === 0 ? { status: 422, code: 'LIMIT_EXCEEDED' } : 'ok')
    const saver = makeSaver(fake)
    saver.set('q3', { option: null, text: 'too many words' })
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q3')).toBe('rejected')
    expect(saver.getSnapshot().notes.q3).toBeTruthy()
    await vi.advanceTimersByTimeAsync(60000)
    expect(fake.calls).toHaveLength(1)

    saver.set('q3', { option: null, text: 'short' }) // an edit is a new try
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q3')).toBe('saved')
    expect(fake.server.answers.q3.answer_text).toBe('short')
  })

  it('lets the student discard a refused answer and shows what the server holds', async () => {
    const fake = fakeApi()
    fake.plan = () => ({ status: 409, code: 'CHOICE_LIMIT' })
    const saver = makeSaver(fake, { q1: pick('a') })
    saver.set('q1', pick('b'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q1')).toBe('rejected')
    saver.discard('q1')
    expect(saver.getSnapshot().answers.q1.option).toBe('a')
    expect(status(saver, 'q1')).toBe('saved')
  })

  it('counts a request with no reply as lost after the timeout, then retries', async () => {
    const fake = fakeApi()
    fake.plan = (_id, n) => (n === 0 ? 'hang' : 'ok')
    const saver = makeSaver(fake)
    saver.set('q1', pick('a'))
    await vi.advanceTimersByTimeAsync(14999)
    expect(status(saver, 'q1')).toBe('saving')
    await vi.advanceTimersByTimeAsync(1)
    expect(status(saver, 'q1')).toBe('unsaved')
    await vi.advanceTimersByTimeAsync(1000)
    expect(status(saver, 'q1')).toBe('saved')
  })

  it('sends written text exactly as typed after the typing pause, and a blank clears it', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    saver.set('q3', { option: null, text: '  Two  spaces\n' }, 1200)
    await vi.advanceTimersByTimeAsync(1199)
    expect(fake.calls).toHaveLength(0)
    expect(status(saver, 'q3')).toBe('saving')
    await vi.advanceTimersByTimeAsync(1)
    expect(fake.calls[0].body).toEqual({ answer_text: '  Two  spaces\n', expected_revision: 0 })

    saver.set('q3', { option: null, text: '   ' })
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.calls[1].body).toEqual({ answer_text: '   ', expected_revision: 1 })
    expect(status(saver, 'q3')).toBe('saved')
  })

  it('flush sends a waiting typed answer at once and resolves when the pass is over', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    saver.set('q3', { option: null, text: 'half an ans' }, 1200)
    await saver.flush()
    expect(fake.server.answers.q3.answer_text).toBe('half an ans')
    expect(saver.unresolved()).toEqual([])
  })

  it('sends a typed answer once more if the page is left before the typing pause ends', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    saver.set('q3', { option: null, text: 'half an answer' }, 1200)
    saver.stop()
    await vi.advanceTimersByTimeAsync(0)
    expect(fake.server.answers.q3.answer_text).toBe('half an answer')
  })

  it('flush reports what is still unsaved when the network is down', async () => {
    const fake = fakeApi()
    fake.plan = () => 'drop-request'
    const saver = makeSaver(fake)
    saver.set('q1', pick('a'))
    saver.set('q2', pick('a'))
    await saver.flush()
    expect(saver.unresolved()).toEqual(['q1', 'q2'])
  })

  it('runs an exclusive call after the saves and adopts the revision it returns', async () => {
    const fake = fakeApi()
    const saver = makeSaver(fake)
    saver.set('q1', pick('a'))
    const closeSection = vi.fn(async () => {
      fake.server.revision += 1 // the server bumps the revision
      return { result: 'closed', revision: fake.server.revision }
    })
    const result = await saver.exclusive(closeSection)
    expect(result).toBe('closed')
    expect(fake.server.answers.q1.selected_option_id).toBe('a') // the save ran first
    saver.set('q2', pick('b'))
    await vi.advanceTimersByTimeAsync(0)
    expect(status(saver, 'q2')).toBe('saved') // used the new revision: no conflict
    expect(fake.loads).toBe(0)
  })
})
