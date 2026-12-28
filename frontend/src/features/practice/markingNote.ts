import type { AttemptQuestion } from '@/api/attempts'

/** How a question will be assessed, in plain words, before the student submits (FR-013, SRS 4.9.2). */
export function markingNote(question: Pick<AttemptQuestion, 'type' | 'marking_mode'>): string {
  switch (question.marking_mode) {
    case 'AI_ESTIMATE':
      return 'AI practice marks reflect rubric coverage or, without a rubric, relevance and reasoning (capped at 80%). Check facts against your sources.'
    case 'FEEDBACK_ONLY':
      return 'Feedback only: you get concept feedback and writing checks, but no automatic mark.'
    case 'UNMARKED':
      return 'Writing practice: your answer is saved, but there is no mark and no AI feedback.'
    case 'REVIEWER':
      return 'Reviewer assessed: you get length and layout checks, but no automatic mark.'
    default:
      return question.type === 'SHORT'
        ? 'Marked automatically against the accepted answers. An answer that matches none is held for review, not marked wrong.'
        : 'Marked automatically against the answer key.'
  }
}
