import { RequestReview } from '@/features/feedback/Reviews'
import type { ResultItem } from '@/api/attempts'
import { Card } from '@/components/ui/Card'

import { WrittenFeedback } from './WrittenFeedback'

const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

const STATUS_TEXT: Record<string, string> = {
  NOT_ANSWERED: 'Not answered',
  NEEDS_REVIEW: 'Needs review',
  NOT_MARKED: 'Not marked (writing practice)',
  NOT_AUTO_GRADED: 'Not marked automatically',
  FEEDBACK_PENDING: 'Feedback pending',
  FEEDBACK_READY: 'Concept feedback',
  GUIDANCE_ONLY: 'Guidance only',
  FEEDBACK_UNAVAILABLE: 'Feedback unavailable',
  ERROR: 'Could not be marked',
}

function markText(item: ResultItem): string {
  if (item.mark !== null) return `${item.mark} / ${item.max_mark}`
  return STATUS_TEXT[item.item_status ?? ''] ?? 'No mark'
}

/**
 * Per-question review (MCQ result Figma 29-453; written answers Figma 20-2 and 48-768).
 * Never shows a mark the server did not send.
 */
export function ResultItems({
  items,
  attemptId,
  numbers,
}: {
  attemptId: string
  items: ResultItem[]
  /** Paper numbers by question id (mock papers); otherwise 1, 2, 3 ... */
  numbers?: Record<string, string>
}) {
  return (
    <section aria-label="Question review" className="space-y-4">
      <h2>Review your answers</h2>
      {items.map((item, index) => (
        <Card key={item.question_id} className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="eyebrow">Question {numbers?.[item.question_id] ?? index + 1}</p>
            <p className="shrink-0 font-semibold tabular-nums text-heading">{markText(item)}</p>
          </div>
          <p className="whitespace-pre-line font-serif text-xl leading-relaxed text-heading wrap-anywhere">
            {item.prompt}
          </p>
          {item.type === 'MCQ' && item.options ? (
            <>
              <ul className="space-y-2">
                {item.options.map((option, i) => {
                  const chosen = option.id === item.selected_option_id
                  const correct = option.id === item.correct_option_id
                  return (
                    <li
                      key={option.id}
                      className={`flex gap-3 rounded-md border p-3 text-[15px] ${
                        correct
                          ? 'border-success bg-success-surface'
                          : chosen
                            ? 'border-error bg-error-surface'
                            : 'border-line'
                      }`}
                    >
                      <span className="font-medium">{LETTERS[i]}</span>
                      <span className="min-w-0 flex-1 wrap-anywhere">{option.text}</span>
                      {chosen && <span className="text-[13px]">Your answer</span>}
                      {correct && <span className="text-[13px] font-medium">Correct</span>}
                    </li>
                  )
                })}
              </ul>
              {item.explanation && (
                <p className="whitespace-pre-wrap rounded-md bg-sage p-3 text-[15px]">
                  <span className="font-medium">Explanation: </span>
                  {item.explanation}
                </p>
              )}
            </>
          ) : item.type !== 'SHORT' && item.answer_text ? (
            <WrittenFeedback
              key={attemptId + item.question_id}
              attemptId={attemptId}
              item={item}
              index={index}
            />
          ) : (
            <div className="space-y-2 text-[15px]">
              <p className="whitespace-pre-wrap">
                <span className="font-medium">Your answer: </span>
                {item.answer_text ?? 'Not answered'}
              </p>
            </div>
          )}
          {item.item_status !== 'WRITING_ESTIMATE' &&
            item.feedback.length > 0 &&
            !(
              (item.method === 'WRITTEN' || item.method === 'SEMANTIC_FEEDBACK') &&
              ['FEEDBACK_READY', 'GUIDANCE_ONLY', 'FEEDBACK_UNAVAILABLE'].includes(
                item.item_status ?? '',
              )
            ) && (
              <ul className="list-disc space-y-1 pl-5 text-[15px] text-muted">
                {item.feedback.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            )}
          {item.type !== 'MCQ' &&
            item.answer_text?.trim() &&
            (item.mark === null || item.type !== 'SHORT') && (
              <RequestReview attempt={attemptId} question={item.question_id} />
            )}
        </Card>
      ))}
    </section>
  )
}
