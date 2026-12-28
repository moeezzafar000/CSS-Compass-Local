import { useQueryClient } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type MouseEvent,
} from 'react'
import { Link, useNavigate } from 'react-router'

import { getAttempt, submitAttempt, type AttemptDetail } from '@/api/attempts'
import { closeSection } from '@/api/mockPapers'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextAreaField } from '@/components/ui/TextAreaField'

import {
  AnswerSaver,
  isAnswered,
  saveConfig,
  serverAnswers,
  type Answer,
  type SaveStatus,
} from './answerSaver'
import { ClosedSummary } from './ClosedSummary'
import { describeAnswer } from './describeAnswer'
import { Dialog } from './Dialog'
import { practiceErrorMessage } from './errors'
import { indexPaper, lockReason, secondsUntil, shortNumber } from './paper'
import { QuestionPalette, type PaletteGroup } from './QuestionPalette'
import { UnsavedAnswers, type UnsavedItem } from './UnsavedAnswers'
import { markingNote } from './markingNote'
import { formatClock, useCountdown } from './useCountdown'
import { counterText, overLimitText, wordStatus } from './wordCount'

const NO_ANSWER: Answer = { option: null, text: '' }
// A numeric short question takes one number (D52); the server makes the final check.
const ONE_NUMBER = /^\s*-?\d+(?:[.,]\d+)*\s*$/
const NUMBER_HINT = 'Enter one number, such as 3.14, with no units or words.'
/** From this many seconds left, every change is sent at once (no typing pause). */
const FINAL_SAVE_SECONDS = 10
const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

// Only positions are kept for this tab. Answers and grades remain server-owned.
function readFlags(key: string, count: number): Set<number> {
  try {
    const values: unknown = JSON.parse(sessionStorage.getItem(key) ?? '[]')
    if (Array.isArray(values))
      return new Set(values.filter((n) => Number.isInteger(n) && n >= 0 && n < count))
  } catch {
    // Storage may be blocked. The quiz can still use in-memory flags.
  }
  return new Set()
}

function saveFlags(key: string, flags: Set<number>) {
  try {
    if (flags.size) sessionStorage.setItem(key, JSON.stringify([...flags]))
    else sessionStorage.removeItem(key)
  } catch {
    // Never block autosave or submission on local storage.
  }
}

function secondsLeft(attempt: AttemptDetail): number | null {
  if (!attempt.deadline) return null
  return Math.max(
    0,
    Math.round((Date.parse(attempt.deadline) - Date.parse(attempt.server_time)) / 1000),
  )
}

/** SCR-07 the quiz or exam screen. Every answer is kept until the server has confirmed it. */
export function Quiz({
  attempt,
  title,
  onFinished,
}: {
  attempt: AttemptDetail
  title: string
  onFinished: () => void
}) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const questions = attempt.questions
  const [index, setIndex] = useState(0)
  const flagKey = 'aspirant:flags:' + attempt.id
  const [flagged, setFlagged] = useState(() => readFlags(flagKey, questions.length))
  useEffect(() => saveFlags(flagKey, flagged), [flagKey, flagged])
  const [problem, setProblem] = useState<unknown>(null)
  const [submitError, setSubmitError] = useState<unknown>(null)
  const [dialog, setDialog] = useState<
    'submit' | 'timeup' | 'handin' | 'collected' | 'leave' | null
  >(null)
  const [submitting, setSubmitting] = useState(false)
  const submitLock = useRef(false)
  // Why saving stopped: the clock ran out (this page saw it) or the server said "closed".
  const [ended, setEnded] = useState<'deadline' | null>(null)
  // The attempt as the server holds it after closing, to tell the student what was saved.
  const [finalDetail, setFinalDetail] = useState<AttemptDetail | null>(null)

  // Every answer lives in the saver until the server confirms it (see answerSaver.ts).
  const [saver] = useState(
    () =>
      new AnswerSaver(
        attempt.id,
        attempt.questions.map((q) => q.question_id),
        Object.fromEntries(
          attempt.questions.map((q) => [q.question_id, q.type === 'MCQ' ? 'MCQ' : 'TEXT']),
        ),
        serverAnswers(attempt),
        attempt.revision,
      ),
  )
  useEffect(() => {
    saver.start()
    return () => saver.stop()
  }, [saver])
  const snap = useSyncExternalStore(saver.subscribe, saver.getSnapshot)
  const answers = snap.answers
  const closed = snap.closed || ended !== null

  const question = questions[index]

  // T5 mock paper: parts, numbering and the Part I clock. All null for other modes.
  const paper = useMemo(() => (attempt.paper ? indexPaper(attempt.paper) : null), [attempt.paper])
  const timedLeftAtLoad = secondsUntil(paper?.timed?.closes_at ?? null, attempt.server_time)
  const [timedClosed, setTimedClosed] = useState(timedLeftAtLoad === 0)

  // Leaving the page with answers that never reached the server would lose them.
  const unresolvedCount = snap.unresolved.length
  useEffect(() => {
    if (unresolvedCount === 0) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unresolvedCount])

  // Once closed, ask the server what it kept. Nothing is retried after this: it is final.
  useEffect(() => {
    if (!closed) return
    let stopped = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const check = async () => {
      try {
        const fresh = await getAttempt(attempt.id)
        if (stopped) return
        if (fresh.status !== 'IN_PROGRESS') {
          saver.markClosed()
          setFinalDetail(fresh)
          return
        }
      } catch {
        // keep asking; nothing is lost while we wait
      }
      if (!stopped) timer = setTimeout(check, 2000)
    }
    void check()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [closed, attempt.id, saver])

  function choose(optionId: string) {
    const id = question.question_id
    const next = answers[id]?.option === optionId ? null : optionId
    saver.set(id, { option: next, text: '' })
  }

  function type(text: string) {
    // Near the end, a typing pause could carry the save past the deadline: send it at once.
    const delay = lastSeconds ? 0 : saveConfig.typeDelayMs
    saver.set(question.question_id, { option: null, text }, delay)
  }

  /** Move on at once; whatever is still unsaved keeps going in the background. */
  function go(next: number) {
    setIndex(Math.min(questions.length - 1, Math.max(0, next)))
    void saver.flush()
  }

  // Time ran out: the server closes the attempt itself. Try once more to save, then ask it.
  const timeUp = useCallback(() => {
    setEnded('deadline')
    setDialog('timeup')
    void saver.flush()
  }, [saver])
  const left = useCountdown(secondsLeft(attempt), timeUp)
  const firstAfterTimed = paper?.timed
    ? questions.findIndex((q) => paper.sectionOf[q.question_id] !== paper.timed)
    : -1
  const timedLeft = useCountdown(timedClosed ? null : timedLeftAtLoad, () => {
    setTimedClosed(true)
    if (firstAfterTimed >= 0) setDialog((current) => current ?? 'collected')
  })
  // The server takes no save once its clock reaches the deadline (FR-015, issue 42). In the
  // last seconds, push anything still waiting so it lands before the deadline, not after it.
  const lastSeconds =
    (left !== null && left <= FINAL_SAVE_SECONDS) ||
    (timedLeft !== null && timedLeft <= FINAL_SAVE_SECONDS)
  useEffect(() => {
    if (lastSeconds) void saver.flush()
  }, [lastSeconds, saver])

  /** Open the review dialog now; it shows saving, then what is unsaved, then the real review. */
  function review() {
    setSubmitError(null)
    setDialog('submit')
    void saver.flush()
  }

  /** Hand in Part I early: the server moves its closing time to now and Part II opens. */
  async function handIn() {
    if (!paper?.timed || submitLock.current) return
    const key = paper.timed.key
    submitLock.current = true
    setSubmitting(true)
    try {
      await saver.flush()
      // Answers still unsaved would be locked out of Part I for good: wait until they are safe.
      if (saver.unresolved().length > 0) return
      await saver.exclusive(async () => {
        const result = await closeSection(attempt.id, key)
        return { result, revision: result.revision }
      })
      setTimedClosed(true)
      setDialog(null)
      if (firstAfterTimed >= 0) setIndex(firstAfterTimed)
    } catch (error) {
      setProblem(error)
      setDialog(null)
    } finally {
      submitLock.current = false
      setSubmitting(false)
    }
  }

  async function submit() {
    if (submitLock.current) return // a double click sends one submit, not two
    submitLock.current = true
    setSubmitting(true)
    setSubmitError(null)
    try {
      await saver.flush()
      // Never submit over answers the server does not hold: the dialog lists them instead.
      if (saver.unresolved().length > 0) return
      await submitAttempt(attempt.id)
      saveFlags(flagKey, new Set())
      await client.invalidateQueries({ queryKey: ['attempt', attempt.id] })
      onFinished()
    } catch (error) {
      setSubmitError(error)
    } finally {
      submitLock.current = false
      setSubmitting(false)
    }
  }

  /** Leave the quiz. With unsaved answers, try once more, then ask. */
  function exit(event: MouseEvent) {
    if (snap.unresolved.length === 0) return
    event.preventDefault()
    void saver.flush().then(() => {
      if (saver.unresolved().length === 0) navigate('/practice/history')
      else setDialog('leave')
    })
  }

  const states = questions.map((q, i) => {
    const status = snap.status[q.question_id]
    return {
      // An answer the server refused is shown, but never counted as answered.
      answered: isAnswered(answers[q.question_id]) && status !== 'rejected',
      flagged: flagged.has(i),
      save: status,
    }
  })
  const answeredCount = states.filter((s) => s.answered).length
  const flaggedCount = flagged.size
  const current = answers[question.question_id] ?? NO_ANSWER
  // The same count and limit the server applies, so the screen never promises more than it takes.
  const writing = wordStatus(current.text, question.word_limit)
  const tooLong = overLimitText(writing)
  const notNumber =
    question.numeric && current.text.trim() !== '' && !ONE_NUMBER.test(current.text)
      ? NUMBER_HINT
      : null
  const isPaper = attempt.mode === 'MOCK_PAPER'
  // A practice set with nothing answered cannot be submitted (FR-023); a paper can be handed
  // in with every question skipped.
  const nothingAnswered = answeredCount === 0
  const last = index === questions.length - 1
  const currentSave: SaveStatus = snap.status[question.question_id] ?? 'saved'

  const section = paper?.sectionOf[question.question_id]
  const answeredIn = (ids: string[]) =>
    ids.filter((id) => states[questions.findIndex((q) => q.question_id === id)]?.answered).length
  const lock = paper
    ? lockReason(
        section,
        paper,
        timedClosed,
        states[index].answered,
        section ? answeredIn(section.question_ids) : 0,
      )
    : null
  const groups: PaletteGroup[] | undefined = attempt.paper?.sections.map((s) => ({
    title: s.title,
    note: s.compulsory ? 'All compulsory' : `${answeredIn(s.question_ids)} of ${s.attempt} chosen`,
    items: s.question_ids.map((id) => questions.findIndex((q) => q.question_id === id)),
  }))
  const labels = paper
    ? questions.map((q) => shortNumber(paper.numberOf[q.question_id] ?? ''))
    : undefined
  const labelOf = (i: number) => labels?.[i] || String(i + 1)

  const unsavedItems: UnsavedItem[] = snap.unresolved.map((id) => {
    const i = questions.findIndex((q) => q.question_id === id)
    return {
      id,
      index: i,
      label: labelOf(i),
      status: snap.status[id],
      note: snap.notes[id],
      theirs: snap.server[id],
    }
  })
  const needsAttention = unsavedItems.filter((i) => i.status !== 'saving')
  const notSavedCount = unsavedItems.filter((i) => i.status !== 'saving').length
  const savingCount = unsavedItems.length - notSavedCount
  const unsavedList = (
    <UnsavedAnswers
      items={unsavedItems}
      trouble={snap.trouble}
      busy={snap.busy}
      describe={(i, answer) => describeAnswer(questions[i], answer)}
      onGo={(i) => {
        setDialog(null)
        go(i)
      }}
      onRetry={() => void saver.flush()}
      onUseSaved={(id) => saver.useSavedAnswer(id)}
      onKeepMine={(id) => saver.keepMyAnswer(id)}
      onDiscard={(id) => saver.discard(id)}
    />
  )
  const saveLine =
    notSavedCount > 0
      ? `${notSavedCount} ${notSavedCount === 1 ? 'answer' : 'answers'} not saved`
      : savingCount > 0
        ? 'Saving…'
        : snap.savedAt
          ? `Saved at ${new Date(snap.savedAt).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
          : ''

  return (
    <div className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b border-line bg-surface px-6 py-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium text-heading">{title}</p>
          <p className="text-[13px] text-muted">
            {attempt.paper
              ? `${attempt.paper.total_marks} marks · ${questions.length} questions`
              : `${questions.length} questions`}
          </p>
        </div>
        {paper?.timed && !timedClosed && timedLeft !== null && (
          <p
            className="rounded-md bg-surface px-3 py-1.5 text-heading ring-1 ring-line"
            aria-label={`${paper.timed.title}: ${formatClock(timedLeft)} left`}
          >
            <span className="text-[13px] text-muted">{paper.timed.title}</span>{' '}
            <span className="font-semibold tabular-nums">{formatClock(timedLeft)}</span>
          </p>
        )}
        {left !== null && (
          <p
            className="rounded-md bg-sage px-3 py-1.5 text-heading"
            aria-label={`${formatClock(left)} remaining`}
          >
            <span className="font-semibold tabular-nums">{formatClock(left)}</span>{' '}
            <span className="text-[13px] text-muted">remaining</span>
          </p>
        )}
        <p
          role="status"
          className={`text-[13px] ${notSavedCount > 0 ? 'font-semibold text-warning' : 'text-muted'}`}
        >
          {saveLine}
        </p>
        <Link to="/practice/history" className="font-semibold text-heading" onClick={exit}>
          Exit
        </Link>
        {paper?.timed && !timedClosed && (
          <Button
            variant="secondary"
            onClick={() => {
              setDialog('handin')
              void saver.flush()
            }}
          >
            Hand in {paper.timed.title.split(' (')[0]}
          </Button>
        )}
        <Button variant="secondary" onClick={review}>
          Review and submit
        </Button>
      </header>

      <div className="grid gap-8 px-6 py-8 lg:grid-cols-[minmax(0,1fr)_320px] lg:px-10">
        <main className="mx-auto w-full max-w-2xl space-y-6">
          {problem !== null && <Alert tone="error">{practiceErrorMessage(problem)}</Alert>}
          {needsAttention.length > 0 && !closed && dialog === null && (
            <Alert tone="warning">{unsavedList}</Alert>
          )}
          {snap.notices.length > 0 && (
            <Alert tone="info">
              {snap.notices.map((n) => {
                const i = questions.findIndex((q) => q.question_id === n.question_id)
                return (
                  <p key={n.question_id}>
                    Question {labelOf(i)} {n.text}
                  </p>
                )
              })}
              <Button variant="ghost" onClick={() => saver.clearNotices()}>
                Dismiss
              </Button>
            </Alert>
          )}
          {section && (
            <section aria-label={section.title} className="space-y-1 border-b border-line pb-3">
              <h2 className="text-lg">{section.title}</h2>
              {section.instructions.map((line) => (
                <p key={line} className="text-[13px] text-muted">
                  {line}
                </p>
              ))}
            </section>
          )}
          <p className="eyebrow">
            {paper
              ? `Question ${paper.numberOf[question.question_id]} · ${question.max_mark} ${question.max_mark === 1 ? 'mark' : 'marks'}`
              : `Question ${index + 1} of ${questions.length}`}
          </p>
          <h1 className="whitespace-pre-line text-2xl leading-snug wrap-anywhere sm:text-3xl">
            {question.prompt}
          </h1>
          <p className="text-[13px] text-muted">{markingNote(question)}</p>
          {lock && <Alert tone="info">{lock}</Alert>}

          {question.type === 'MCQ' ? (
            <fieldset className="space-y-3">
              <legend className="sr-only">Choose one answer</legend>
              {question.options?.map((option, i) => (
                <label
                  key={option.id}
                  className={`flex cursor-pointer items-center gap-3 rounded-md border p-4 ${
                    current.option === option.id
                      ? 'border-2 border-action bg-sage'
                      : 'border-line bg-surface'
                  }`}
                >
                  <input
                    type="radio"
                    name={`q-${question.question_id}`}
                    checked={current.option === option.id}
                    disabled={lock !== null}
                    onChange={() => choose(option.id)}
                    onClick={() => current.option === option.id && choose(option.id)}
                  />
                  <span className="font-medium">{LETTERS[i]}</span>
                  <span>{option.text}</span>
                </label>
              ))}
            </fieldset>
          ) : (
            <TextAreaField
              label="Your answer"
              value={current.text}
              readOnly={lock !== null && !states[index].answered}
              disabled={lock !== null && states[index].answered && !!section?.closes_at}
              onChange={(e) => type(e.target.value)}
              onBlur={() => void saver.flush()}
              rows={question.numeric ? 2 : 12}
              inputMode={question.numeric ? 'decimal' : undefined}
              error={tooLong ? `${counterText(writing)}. ${tooLong}` : (notNumber ?? undefined)}
              hint={
                question.numeric
                  ? `${NUMBER_HINT} Saved automatically as you pause.`
                  : `${counterText(writing)}. Saved automatically as you pause.`
              }
            />
          )}
          <p
            data-testid="question-save-state"
            className={`text-[13px] ${currentSave === 'saved' || currentSave === 'saving' ? 'text-muted' : 'font-semibold text-warning'}`}
          >
            {tooLong
              ? 'Over the word limit: this version is not saved yet'
              : states[index].answered || currentSave !== 'saved'
                ? currentSave === 'saved'
                  ? 'Answered and saved'
                  : currentSave === 'saving'
                    ? 'Answered, saving…'
                    : currentSave === 'unsaved'
                      ? `${states[index].answered ? 'Answered' : 'Cleared'}, not saved yet`
                      : currentSave === 'conflict'
                        ? 'Answered, not saved: needs your choice'
                        : 'Not accepted by the server'
                : 'Not answered'}
          </p>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-3">
              <Button variant="secondary" disabled={index === 0} onClick={() => go(index - 1)}>
                Previous
              </Button>
              <Button
                variant="ghost"
                onClick={() =>
                  setFlagged((set) => {
                    const next = new Set(set)
                    if (!next.delete(index)) next.add(index)
                    return next
                  })
                }
              >
                {flagged.has(index) ? 'Remove flag' : 'Flag for review'}
              </Button>
            </div>
            {last ? (
              <Button onClick={review}>Review and submit</Button>
            ) : (
              <Button onClick={() => go(index + 1)}>Next question →</Button>
            )}
          </div>
          <p className="text-[13px] text-muted">
            Answers are saved to the server as you give them. If a save fails, the answer stays on
            this page and is sent again, and you cannot submit until every answer is saved. The
            timer is set by the server: only answers saved before the deadline are marked.
          </p>
        </main>
        <aside className="space-y-4">
          <QuestionPalette
            states={states}
            current={index}
            onGo={(i) => void go(i)}
            groups={groups}
            labels={labels}
          />
          <Alert tone="info">
            <strong>How this is marked.</strong> Marked after you submit. Correct answers are shown
            only after the attempt closes.
          </Alert>
        </aside>
      </div>

      {dialog === 'submit' && unsavedItems.length > 0 && (
        <Dialog title="Some answers are not saved yet" onCancel={() => setDialog(null)}>
          <p>
            You cannot submit until every answer is saved, so none of them is left out of your
            marks.
          </p>
          {unsavedList}
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              Keep working
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'submit' && unsavedItems.length === 0 && (
        <Dialog title="Submit your answers?" onCancel={() => setDialog(null)}>
          {submitError !== null && <Alert tone="error">{practiceErrorMessage(submitError)}</Alert>}
          <p>
            You have answered {answeredCount} of {questions.length} questions. Every answer is
            saved.
            {!isPaper &&
              !nothingAnswered &&
              questions.length - answeredCount > 0 &&
              ` The ${questions.length - answeredCount} you have not answered will earn no credit.`}
            {flaggedCount > 0 &&
              ` ${flaggedCount} ${flaggedCount === 1 ? 'question is' : 'questions are'} flagged for review.`}
          </p>
          {nothingAnswered && !isPaper && (
            <Alert tone="error">
              You have not answered any question yet. Answer at least one before you submit.
            </Alert>
          )}
          {nothingAnswered && isPaper && (
            <Alert tone="warning">
              You have not answered any question. If you hand the paper in now, every question is
              recorded as skipped.
            </Alert>
          )}
          {attempt.paper && (
            <ul className="space-y-1 text-[15px]">
              {attempt.paper.sections.map((s) => (
                <li key={s.key}>
                  {s.title}: {answeredIn(s.question_ids)} answered
                  {s.compulsory ? ` of ${s.question_count}` : `, ${s.attempt} to attempt`}
                  {s.compulsory &&
                    answeredIn(s.question_ids) < s.question_count &&
                    `, ${s.question_count - answeredIn(s.question_ids)} skipped`}
                </li>
              ))}
            </ul>
          )}
          <p>After you submit, you cannot change your answers.</p>
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              Keep working
            </Button>
            <Button onClick={submit} disabled={submitting || (nothingAnswered && !isPaper)}>
              {submitting ? 'Submitting…' : submitError !== null ? 'Try again' : 'Submit answers'}
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'leave' && (
        <Dialog title="Leave with unsaved answers?" onCancel={() => setDialog(null)}>
          <p>
            These answers have not reached the server. If you leave now they are lost and will not
            be marked.
          </p>
          {unsavedList}
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              Stay and keep trying
            </Button>
            <Button variant="secondary" onClick={() => navigate('/practice/history')}>
              Leave without saving
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'timeup' && (
        <Dialog title="Time is up">
          <p>The server closed this attempt when the timer reached zero.</p>
          <ClosedSummary
            questions={questions}
            labels={questions.map((_, i) => labelOf(i))}
            answers={answers}
            final={finalDetail}
          />
          <div className="flex justify-end">
            <Button onClick={onFinished} disabled={finalDetail === null}>
              {finalDetail !== null ? 'See your result' : 'Closing your attempt…'}
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'handin' && paper?.timed && unsavedItems.length > 0 && (
        <Dialog title="Some answers are not saved yet" onCancel={() => setDialog(null)}>
          <p>
            {paper.timed.title} cannot be handed in until every answer is saved, because it cannot
            change afterwards.
          </p>
          {unsavedList}
          <div className="flex justify-end">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              Keep working
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'handin' && paper?.timed && unsavedItems.length === 0 && (
        <Dialog title={`Hand in ${paper.timed.title}?`} onCancel={() => setDialog(null)}>
          <p>
            You have answered {answeredIn(paper.timed.question_ids)} of {paper.timed.question_count}
            . After handing it in you cannot change these answers.
          </p>
          <p>The next part opens straight away. The paper's own time keeps running.</p>
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              Keep working
            </Button>
            <Button onClick={handIn} disabled={submitting}>
              {submitting ? 'Handing in…' : 'Hand it in'}
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === 'collected' && paper?.timed && (
        <Dialog title={`${paper.timed.title} has been collected`}>
          <p>
            Its time is over. The answers the server had saved are kept. Any answer still unsaved is
            listed on the page. The next part is open now.
          </p>
          <div className="flex justify-end">
            <Button
              onClick={() => {
                setDialog(null)
                if (firstAfterTimed >= 0) void go(firstAfterTimed)
              }}
            >
              Go to the next part
            </Button>
          </div>
        </Dialog>
      )}
      {closed && dialog === null && (
        <Dialog title="This attempt has closed">
          <p>The attempt is no longer open, so no more answers can be saved.</p>
          <ClosedSummary
            questions={questions}
            labels={questions.map((_, i) => labelOf(i))}
            answers={answers}
            final={finalDetail}
          />
          <div className="flex justify-end">
            <Button onClick={onFinished}>See your result</Button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
