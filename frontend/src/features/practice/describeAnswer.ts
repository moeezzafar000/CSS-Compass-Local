import type { AttemptQuestion } from '@/api/attempts'

import type { Answer } from './answerSaver'

/** An answer in words: the chosen option, or the start of what was written. */
export function describeAnswer(question: AttemptQuestion, answer: Answer): string {
  if (question.type === 'MCQ') {
    const option = question.options?.find((o) => o.id === answer.option)
    return option ? `"${option.text}"` : 'no answer'
  }
  const text = answer.text.trim()
  if (!text) return 'no answer'
  return `"${text.length > 80 ? `${text.slice(0, 80)}…` : text}"`
}
