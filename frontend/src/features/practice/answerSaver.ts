import { getAttempt, saveResponse, type AttemptDetail, type ResponseBody } from '@/api/attempts'
import { ApiError } from '@/api/client'

import { practiceErrorMessage } from './errors'

/** What the student has chosen or typed for one question. */
export type Answer = { option: string | null; text: string }

/**
 * Where one question's answer stands:
 * - saved: the server holds exactly what is on the page;
 * - saving: a save is waiting or on its way;
 * - unsaved: the last save failed (or has not been tried yet). The answer is kept on the page
 *   and sent again by itself;
 * - conflict: another tab or device saved a different answer first. Nothing is overwritten
 *   until the student picks one;
 * - rejected: the server refused it for good (word limit, part closed, choice limit).
 */
export type SaveStatus = 'saved' | 'saving' | 'unsaved' | 'conflict' | 'rejected'

/** Tunables. Tests shorten them. */
export const saveConfig = {
  /** Wait after the last keystroke before a written answer is sent. */
  typeDelayMs: 1200,
  /** Wait before sending a failed save again: 1 s, 2 s, 4 s ... then every 15 s. */
  retryDelaysMs: [1000, 2000, 4000, 8000, 15000],
  /** A save with no reply by now counts as lost and is checked against the server. */
  requestTimeoutMs: 15000,
}

export interface SaverApi {
  save(
    attemptId: string,
    questionId: string,
    body: ResponseBody,
    signal: AbortSignal,
  ): Promise<{ revision: number; saved_at: string }>
  load(attemptId: string, signal: AbortSignal): Promise<AttemptDetail>
}

const realApi: SaverApi = {
  save: (id, questionId, body, signal) => saveResponse(id, questionId, body, signal),
  load: (id, signal) => getAttempt(id, signal),
}

export interface SaverSnapshot {
  /** What is on the page for every question. */
  answers: Record<string, Answer>
  status: Record<string, SaveStatus>
  /** Why a question is `rejected`, or what the other tab saved for a `conflict`. */
  notes: Record<string, string>
  /** The other tab's answer for each `conflict`. */
  server: Record<string, Answer>
  /** Question ids that are not `saved`, in question order. */
  unresolved: string[]
  /** A save is waiting or running. */
  busy: boolean
  /** The last failed save looked like a lost connection, or a server fault. */
  trouble: 'network' | 'server' | null
  savedAt: string | null
  /** The server has closed the attempt: nothing more can be saved. */
  closed: boolean
  /** Answers replaced by a newer one saved in another tab or device. */
  notices: { question_id: string; text: string }[]
}

const EMPTY: Answer = { option: null, text: '' }

/** The form the server stores: a blank text is no answer. */
function stored(answer: Answer | undefined): Answer {
  const text = answer?.text ?? ''
  return { option: answer?.option ?? null, text: text.trim() === '' ? '' : text }
}

export function sameAnswer(a: Answer | undefined, b: Answer | undefined): boolean {
  const x = stored(a)
  const y = stored(b)
  return x.option === y.option && x.text === y.text
}

export function isAnswered(answer: Answer | undefined): boolean {
  const a = stored(answer)
  return a.option !== null || a.text !== ''
}

/** The answers an attempt holds on the server, by question id. */
export function serverAnswers(attempt: AttemptDetail): Record<string, Answer> {
  return Object.fromEntries(
    attempt.responses.map((r) => [
      r.question_id,
      { option: r.selected_option_id, text: r.answer_text ?? '' },
    ]),
  )
}

type Outcome = 'continue' | 'stop'

/**
 * Keeps every answer the student gives until the server has confirmed it.
 *
 * - Saves go one at a time, because the attempt has one revision that every save must quote.
 * - A change made while a save is running is sent right after it (the latest wins).
 * - A failed save is never dropped: the answer stays dirty, is sent again after 1, 2, 4 ... s,
 *   when the browser comes back online, and whenever the student acts or presses retry.
 * - A lost reply is safe: the repeat save gets 409 REVISION_CONFLICT, so we read the attempt
 *   and compare what the server holds with what we sent. If it is ours we carry on with the
 *   server's revision. If it is someone else's newer answer we keep both and ask the student.
 */
export class AnswerSaver {
  private readonly desired: Record<string, Answer> = {}
  private readonly acked: Record<string, Answer> = {}
  /** Values sent without a confirmed outcome: the server may have stored them. */
  private readonly maybe: Record<string, Answer[]> = {}
  private readonly dirtySince: Record<string, number> = {}
  private readonly failed = new Set<string>()
  private readonly rejected = new Map<string, string>()
  private readonly conflicts = new Map<string, Answer>()
  private readonly timers = new Map<string, ReturnType<typeof setTimeout>>()
  private notices: SaverSnapshot['notices'] = []
  private retryTimer: ReturnType<typeof setTimeout> | null = null
  private retryStep = 0
  private inflight: string | null = null
  private pump: Promise<void> | null = null
  private exclusiveRun: Promise<unknown> | null = null
  private trouble: SaverSnapshot['trouble'] = null
  private savedAt: string | null = null
  private closed = false
  private running = false
  private sequence = 0
  private revision: number
  private snapshot: SaverSnapshot
  private readonly listeners = new Set<() => void>()
  private readonly attemptId: string
  private readonly questionIds: string[]
  private readonly kinds: Record<string, 'MCQ' | 'TEXT'>
  private readonly api: SaverApi

  constructor(
    attemptId: string,
    questionIds: string[],
    kinds: Record<string, 'MCQ' | 'TEXT'>,
    initial: Record<string, Answer>,
    revision: number,
    api: SaverApi = realApi,
  ) {
    this.attemptId = attemptId
    this.questionIds = questionIds
    this.kinds = kinds
    this.api = api
    this.revision = revision
    for (const id of questionIds) {
      this.desired[id] = { ...EMPTY, ...initial[id] }
      this.acked[id] = { ...EMPTY, ...initial[id] }
      this.maybe[id] = []
    }
    this.snapshot = this.build()
  }

  // ---- React binding -------------------------------------------------------------------

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  getSnapshot = (): SaverSnapshot => this.snapshot

  /** Start listening for the connection coming back. Pair with `stop()`. */
  start(): void {
    if (this.running) return
    this.running = true
    window.addEventListener('online', this.onOnline)
    if (this.hasWork()) void this.send()
  }

  /** Stop timers and listeners. Typed answers still waiting for their pause are sent once more. */
  stop(): void {
    this.running = false
    window.removeEventListener('online', this.onOnline)
    this.timers.forEach(clearTimeout)
    this.timers.clear()
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = null
    if (this.hasWork()) void this.send() // best effort: no retry follows
  }

  private onOnline = () => {
    this.retryStep = 0
    void this.send()
  }

  // ---- what the student does -----------------------------------------------------------

  /** Record an answer. It is kept at once; `delayMs` only delays the network call. */
  set(questionId: string, answer: Answer, delayMs = 0): void {
    this.desired[questionId] = { ...answer }
    this.rejected.delete(questionId)
    this.markDirty(questionId)
    this.clearTimer(questionId)
    if (!this.closed) {
      if (delayMs > 0) {
        this.timers.set(
          questionId,
          setTimeout(() => {
            this.timers.delete(questionId)
            void this.send()
          }, delayMs),
        )
      } else {
        void this.send()
      }
    }
    this.emit()
  }

  /** Send everything that is waiting, now, and resolve when this pass is over. */
  async flush(): Promise<void> {
    this.timers.forEach(clearTimeout)
    this.timers.clear()
    this.retryStep = 0
    await this.send()
    this.emit()
  }

  /** Another tab's answer wins: show it and drop ours. */
  useSavedAnswer(questionId: string): void {
    const theirs = this.conflicts.get(questionId)
    if (!theirs) return
    this.conflicts.delete(questionId)
    this.desired[questionId] = { ...theirs }
    this.acked[questionId] = { ...theirs }
    this.maybe[questionId] = []
    this.clearDirty(questionId)
    this.emit()
  }

  /** Our answer wins, on purpose: send it over the other tab's. */
  keepMyAnswer(questionId: string): void {
    if (!this.conflicts.delete(questionId)) return
    this.emit()
    void this.send()
  }

  /** Give up an answer the server refused for good, and show what the server holds. */
  discard(questionId: string): void {
    if (!this.rejected.delete(questionId)) return
    this.desired[questionId] = { ...this.acked[questionId] }
    this.clearDirty(questionId)
    this.emit()
  }

  clearNotices(): void {
    this.notices = []
    this.emit()
  }

  /** The server has said the attempt is closed (deadline, or submitted elsewhere). */
  markClosed(): void {
    this.closed = true
    this.timers.forEach(clearTimeout)
    this.timers.clear()
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = null
    this.emit()
  }

  /**
   * Run a revision-bumping call (closing a mock part) after the saves in progress, with no
   * save running beside it. `run` returns the attempt's new revision.
   */
  async exclusive<T>(run: () => Promise<{ result: T; revision: number }>): Promise<T> {
    while (this.pump) await this.pump
    const job = run()
    this.exclusiveRun = job
    try {
      const { result, revision } = await job
      this.revision = revision
      return result
    } finally {
      this.exclusiveRun = null
    }
  }

  unresolved(): string[] {
    return this.snapshot.unresolved
  }

  // ---- sending -------------------------------------------------------------------------

  private markDirty(id: string): void {
    if (this.isDirty(id)) this.dirtySince[id] ??= ++this.sequence
    else this.clearDirty(id)
  }

  private clearDirty(id: string): void {
    delete this.dirtySince[id]
    this.failed.delete(id)
  }

  private clearTimer(id: string): void {
    const timer = this.timers.get(id)
    if (timer) clearTimeout(timer)
    this.timers.delete(id)
  }

  /**
   * Still to be saved: the page differs from the server, or an earlier save has an unknown
   * outcome (so the server may hold something the page no longer shows).
   */
  private isDirty(id: string): boolean {
    return !sameAnswer(this.desired[id], this.acked[id]) || this.maybe[id].length > 0
  }

  /** Dirty answers the server has not refused and nobody has to decide about. */
  private sendable(): string[] {
    return this.questionIds
      .filter(
        (id) =>
          this.isDirty(id) &&
          !this.conflicts.has(id) &&
          !this.rejected.has(id) &&
          !this.timers.has(id),
      )
      .sort((a, b) => (this.dirtySince[a] ?? 0) - (this.dirtySince[b] ?? 0))
  }

  private hasWork(): boolean {
    return this.sendable().length > 0
  }

  private send(): Promise<void> {
    if (this.closed) return Promise.resolve()
    if (this.exclusiveRun)
      return this.exclusiveRun.then(
        () => this.send(),
        () => this.send(),
      )
    this.pump ??= this.drain().finally(() => {
      this.pump = null
      this.emit()
    })
    return this.pump
  }

  private async drain(): Promise<void> {
    await Promise.resolve() // `send` stores this pass in `pump` first, so the snapshot says busy
    this.emit()
    let reconciles = 0
    for (;;) {
      if (this.closed) break
      const id = this.sendable()[0]
      if (!id) break
      const sent = { ...this.desired[id] }
      this.inflight = id
      this.emit()
      let outcome: Outcome = 'continue'
      try {
        const body = this.body(id, sent)
        const saved = await this.timed((signal) => this.api.save(this.attemptId, id, body, signal))
        this.revision = saved.revision
        this.acked[id] = sent
        this.maybe[id] = []
        this.failed.delete(id)
        this.savedAt = saved.saved_at
        this.trouble = null
        this.retryStep = 0
        if (!this.isDirty(id)) delete this.dirtySince[id]
      } catch (error) {
        this.inflight = null
        if (error instanceof ApiError && error.code === 'REVISION_CONFLICT') {
          reconciles += 1
          outcome = reconciles > 5 ? this.giveUpForNow(id, sent) : await this.reconcile()
        } else {
          outcome = this.failure(id, sent, error)
        }
      }
      this.inflight = null
      this.emit()
      if (outcome === 'stop') break
    }
    this.scheduleRetry()
  }

  private body(id: string, answer: Answer): ResponseBody {
    // `expected_revision` is read at call time, after earlier saves in this pass.
    return this.kinds[id] === 'MCQ'
      ? { selected_option_id: answer.option, expected_revision: this.revision }
      : { answer_text: answer.text, expected_revision: this.revision }
  }

  /** The result of a save we cannot see: keep the answer and decide whether to try again. */
  private failure(id: string, sent: Answer, error: unknown): Outcome {
    if (error instanceof ApiError) {
      if (error.code === 'ATTEMPT_CLOSED') {
        this.markClosed()
        return 'stop'
      }
      const retryable = error.status >= 500 || error.status === 429 || error.status === 408
      if (!retryable && error.status !== 401) {
        this.rejected.set(id, practiceErrorMessage(error))
        this.failed.delete(id)
        return 'continue'
      }
      this.trouble = 'server'
    } else {
      this.trouble = 'network'
    }
    // The server may or may not have stored it before the reply was lost.
    this.maybe[id].push(sent)
    this.failed.add(id)
    return 'stop'
  }

  private giveUpForNow(id: string, sent: Answer): Outcome {
    this.maybe[id].push(sent)
    this.failed.add(id)
    this.trouble = 'server'
    return 'stop'
  }

  /**
   * A 409 REVISION_CONFLICT means the attempt moved on since our last confirmed save: our own
   * lost reply, another tab, or another question. Read the attempt and sort out whose
   * answers are on the server.
   */
  private async reconcile(): Promise<Outcome> {
    let fresh: AttemptDetail
    try {
      fresh = await this.timed((signal) => this.api.load(this.attemptId, signal))
    } catch {
      this.trouble = 'network'
      return 'stop'
    }
    if (fresh.status !== 'IN_PROGRESS') {
      this.markClosed()
      return 'stop'
    }
    this.revision = fresh.revision
    const theirs = serverAnswers(fresh)
    for (const id of this.questionIds) {
      const onServer = { ...EMPTY, ...theirs[id] }
      if (sameAnswer(onServer, this.acked[id])) {
        // Nothing new on the server for this question: a save we doubted never landed.
        this.maybe[id] = []
        continue
      }
      if (
        sameAnswer(onServer, this.desired[id]) ||
        this.maybe[id].some((m) => sameAnswer(m, onServer))
      ) {
        // One of ours reached the server (its reply was lost).
        this.acked[id] = onServer
        this.maybe[id] = []
        this.failed.delete(id)
        if (!this.isDirty(id)) delete this.dirtySince[id]
        continue
      }
      // Someone else saved a different answer, and it is newer than what we last confirmed.
      const hadLocalEdit = !sameAnswer(this.desired[id], this.acked[id]) || this.timers.has(id)
      this.acked[id] = onServer
      this.maybe[id] = []
      if (hadLocalEdit) {
        this.conflicts.set(id, onServer)
        this.failed.delete(id)
      } else {
        this.desired[id] = { ...onServer }
        this.clearDirty(id)
        this.notices = [
          ...this.notices.filter((n) => n.question_id !== id),
          {
            question_id: id,
            text: 'was updated from another tab or device. Showing the saved answer.',
          },
        ]
      }
    }
    return 'continue'
  }

  private scheduleRetry(): void {
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = null
    if (this.closed || !this.running) return
    const waiting = this.sendable().length > 0
    if (!waiting) return
    const delays = saveConfig.retryDelaysMs
    const delay = delays[Math.min(this.retryStep, delays.length - 1)]
    this.retryStep += 1
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null
      void this.send()
    }, delay)
  }

  private timed<T>(run: (signal: AbortSignal) => Promise<T>): Promise<T> {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    const expiry = new Promise<never>((_, reject) => {
      timer = setTimeout(() => {
        controller.abort()
        reject(new Error('timed out'))
      }, saveConfig.requestTimeoutMs)
    })
    return Promise.race([run(controller.signal), expiry]).finally(() => clearTimeout(timer))
  }

  // ---- snapshot ------------------------------------------------------------------------

  private emit(): void {
    this.snapshot = this.build()
    this.listeners.forEach((listener) => listener())
  }

  private statusOf(id: string): SaveStatus {
    if (this.conflicts.has(id)) return 'conflict'
    if (this.rejected.has(id)) return 'rejected'
    if (this.inflight === id) return 'saving'
    if (!this.isDirty(id)) return 'saved'
    if (this.failed.has(id) || this.closed) return 'unsaved'
    if (this.timers.has(id) || this.pump) return 'saving'
    return 'unsaved'
  }

  private build(): SaverSnapshot {
    const status: Record<string, SaveStatus> = {}
    const notes: Record<string, string> = {}
    const server: Record<string, Answer> = {}
    for (const id of this.questionIds) {
      status[id] = this.statusOf(id)
      const reason = this.rejected.get(id)
      if (reason) notes[id] = reason
      const theirs = this.conflicts.get(id)
      if (theirs) server[id] = theirs
    }
    return {
      answers: Object.fromEntries(this.questionIds.map((id) => [id, { ...this.desired[id] }])),
      status,
      notes,
      server,
      unresolved: this.questionIds.filter((id) => status[id] !== 'saved'),
      busy: this.pump !== null || this.timers.size > 0,
      trouble: this.trouble,
      savedAt: this.savedAt,
      closed: this.closed,
      notices: this.notices,
    }
  }
}
