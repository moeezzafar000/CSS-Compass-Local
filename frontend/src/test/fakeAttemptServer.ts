import type { AttemptDetail } from '@/api/attempts'
import { countWords } from '@/features/practice/wordCount'
import { apiError, json } from '@/test/renderApp'

/** What the fake server does with one save request. */
export type SavePlan =
  | 'ok'
  /** The request never reaches the server (cable pulled before sending). */
  | 'drop-request'
  /** The server applies the save but the reply is lost on the way back. */
  | 'drop-reply'
  /** The server answers 503 and applies nothing. */
  | 'unavailable'
  /** The server has closed the attempt (deadline or another tab's submit). */
  | 'closed'
  /** The request waits until `release()` is called, then succeeds. */
  | 'hang'

export interface PutCall {
  question_id: string
  expected_revision: number
  selected_option_id?: string | null
  answer_text?: string
  plan: SavePlan
}

type StoredAnswer = { selected_option_id: string | null; answer_text: string | null }

/**
 * A tiny stand-in for API-15/16/17 that keeps the real rules: a save needs the current
 * revision (else 409 REVISION_CONFLICT), a closed attempt refuses saves (409 ATTEMPT_CLOSED),
 * a second submit freezes nothing new. Tests choose what happens to each save with `plan`.
 */
export function fakeAttemptServer(base: AttemptDetail) {
  const state = {
    revision: base.revision,
    status: base.status,
    responses: {} as Record<string, StoredAnswer>,
  }
  for (const r of base.responses) {
    state.responses[r.question_id] = {
      selected_option_id: r.selected_option_id,
      answer_text: r.answer_text,
    }
  }
  const server = {
    state,
    puts: [] as PutCall[],
    submits: [] as Record<string, StoredAnswer>[],
    submitCalls: 0,
    /** Decide the fate of each save. Default: every save works. */
    plan: ((): SavePlan => 'ok') as (call: PutCall) => SavePlan,
    /** Make the next submit reply get lost after the server applied it. */
    dropNextSubmitReply: false,
    releases: [] as (() => void)[],
    release() {
      server.releases.splice(0).forEach((fn) => fn())
    },
    /** Another tab or device saves an answer behind this page's back. */
    saveElsewhere(questionId: string, answer: Partial<StoredAnswer>) {
      state.responses[questionId] = {
        selected_option_id: answer.selected_option_id ?? null,
        answer_text: answer.answer_text ?? null,
      }
      state.revision += 1
    },
    /** The attempt as GET /attempts/{id} returns it now. */
    detail(): AttemptDetail {
      const responses = Object.entries(state.responses)
        .filter(([, a]) => a.selected_option_id !== null || (a.answer_text ?? '').trim() !== '')
        .map(([question_id, a]) => ({
          question_id,
          selected_option_id: a.selected_option_id,
          answer_text: a.answer_text,
          saved_at: '2026-12-07T10:00:09Z',
        }))
      return {
        ...base,
        status: state.status,
        revision: state.revision,
        responses,
        server_time: base.server_time,
        submitted_at: state.status === 'IN_PROGRESS' ? null : '2026-12-07T10:05:00Z',
        submission_reason: state.status === 'IN_PROGRESS' ? null : 'MANUAL',
      }
    },
    /** Route handlers for mockApi: GET attempt, one PUT per question, and submit. */
    routes() {
      const routes: Record<string, (init: RequestInit) => Response> = {
        [`GET /attempts/${base.id}`]: () => json(server.detail()),
        [`POST /attempts/${base.id}/submit`]: () => {
          server.submitCalls += 1
          // A practice attempt with nothing answered is refused (FR-023).
          const answered = Object.values(state.responses).some(
            (a) => a.selected_option_id !== null || countWords(a.answer_text ?? '') > 0,
          )
          if (state.status === 'IN_PROGRESS' && !answered && base.mode !== 'MOCK_PAPER')
            return apiError(422, 'VALIDATION_FAILED', 'Answer at least one question.', {
              fields: [{ path: 'answers', issue: 'blank_submission' }],
            })
          if (state.status === 'IN_PROGRESS') {
            state.status = 'SUBMITTED'
            state.revision += 1
            server.submits.push({ ...state.responses })
          }
          if (server.dropNextSubmitReply) {
            server.dropNextSubmitReply = false
            throw new TypeError('Failed to fetch')
          }
          return json(
            { attempt_id: base.id, status: state.status, submission_reason: 'MANUAL' },
            202,
          )
        },
      }
      for (const q of base.questions) {
        routes[`PUT /attempts/${base.id}/responses/${q.question_id}`] = (init) =>
          server.put(q.question_id, JSON.parse(init.body as string))
      }
      return routes
    },
    put(questionId: string, body: Omit<PutCall, 'question_id' | 'plan'>): Response {
      const call: PutCall = { ...body, question_id: questionId, plan: 'ok' }
      call.plan = server.plan(call)
      server.puts.push(call)
      const apply = (): Response => {
        if (state.status !== 'IN_PROGRESS' || call.plan === 'closed')
          return apiError(409, 'ATTEMPT_CLOSED', 'This attempt has closed.')
        if (call.expected_revision !== state.revision)
          return apiError(409, 'REVISION_CONFLICT', 'The attempt changed since you loaded it.')
        const limit = base.questions.find((q) => q.question_id === questionId)?.word_limit
        if (limit && countWords(call.answer_text ?? '') > limit)
          return apiError(422, 'LIMIT_EXCEEDED', `The answer is over the ${limit}-word limit.`, {
            fields: [{ path: 'answer_text', issue: 'word_limit_exceeded' }],
          })
        state.responses[questionId] = {
          selected_option_id: call.selected_option_id ?? null,
          answer_text: call.answer_text ?? null,
        }
        state.revision += 1
        return json({
          attempt_id: base.id,
          question_id: questionId,
          revision: state.revision,
          saved: true,
          saved_at: '2026-12-07T10:00:09Z',
        })
      }
      switch (call.plan) {
        case 'drop-request':
          throw new TypeError('Failed to fetch')
        case 'unavailable':
          return apiError(503, 'SERVICE_UNAVAILABLE', 'Try again shortly.')
        case 'drop-reply':
          apply()
          throw new TypeError('Failed to fetch')
        case 'hang':
          // The mock fetch awaits whatever the handler returns, so a promise is allowed here.
          return new Promise<Response>((resolve) => {
            server.releases.push(() => resolve(apply()))
          }) as unknown as Response
        default:
          return apply()
      }
    },
  }
  return server
}

/** An untimed attempt of `count` one-option-pair MCQs, q1 ... qN, options a/b. */
export function mcqAttempt(count: number, over: Partial<AttemptDetail> = {}): AttemptDetail {
  return {
    id: 'b'.repeat(24),
    mode: 'QUESTION_BANK',
    subject_id: 'a'.repeat(24),
    topic_ids: [],
    status: 'IN_PROGRESS',
    started_at: '2026-12-07T10:00:00Z',
    deadline: null,
    time_limit_minutes: null,
    revision: 0,
    questions: Array.from({ length: count }, (_, i) => ({
      question_id: `q${i + 1}`,
      version: 1,
      type: 'MCQ' as const,
      prompt: `Question text ${i + 1}`,
      options: [
        { id: 'a', text: `Option A of ${i + 1}` },
        { id: 'b', text: `Option B of ${i + 1}` },
      ],
      max_mark: 1,
      word_limit: null,
      marking_mode: 'AUTOMATIC' as const,
    })),
    responses: [],
    server_time: '2026-12-07T10:00:05Z',
    submitted_at: null,
    submission_reason: null,
    ...over,
  }
}
