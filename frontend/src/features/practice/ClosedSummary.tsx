import type { AttemptDetail, AttemptQuestion } from '@/api/attempts'

import { isAnswered, sameAnswer, serverAnswers, type Answer } from './answerSaver'
import { describeAnswer } from './describeAnswer'

/**
 * After the server closes an attempt (time up, or closed elsewhere): what it kept, and what
 * the student had on the page that never reached it. The server's copy is what is marked.
 */
export function ClosedSummary({
  questions,
  labels,
  answers,
  final,
}: {
  questions: AttemptQuestion[]
  labels: string[]
  answers: Record<string, Answer>
  /** The attempt as the server now holds it, or null while we are still asking. */
  final: AttemptDetail | null
}) {
  if (!final) return <p>Checking with the server which of your answers were saved…</p>
  const kept = serverAnswers(final)
  const savedCount = questions.filter((q) => isAnswered(kept[q.question_id])).length
  const lost = questions
    .map((q, i) => ({ q, label: labels[i] }))
    .filter(
      ({ q }) =>
        isAnswered(answers[q.question_id]) &&
        !sameAnswer(answers[q.question_id], kept[q.question_id]),
    )
  return (
    <div className="space-y-3">
      <p>
        {savedCount} of {questions.length} questions have a saved answer. Those are the answers that
        will be marked.
      </p>
      {lost.length === 0 ? (
        <p>Everything you answered reached the server. Nothing was lost.</p>
      ) : (
        <>
          <p>
            {lost.length} {lost.length === 1 ? 'answer' : 'answers'} could not be saved before the
            attempt closed and will not be marked:
          </p>
          <ul className="space-y-2">
            {lost.map(({ q, label }) => (
              <li key={q.question_id}>
                <p className="font-semibold text-heading">Question {label}</p>
                <p className="text-[15px]">
                  {isAnswered(kept[q.question_id])
                    ? 'An earlier version of this answer was saved and will be marked instead.'
                    : 'No answer was saved for this question.'}
                </p>
                <details>
                  <summary className="cursor-pointer text-[15px]">
                    Show what you had on the page
                  </summary>
                  <p className="mt-1 whitespace-pre-wrap rounded-sm bg-canvas p-2 text-[15px]">
                    {q.type === 'MCQ'
                      ? describeAnswer(q, answers[q.question_id])
                      : answers[q.question_id].text}
                  </p>
                </details>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
