import type { RecommendationItem } from '@/api/recommendations'
import { label as titleCase } from '@/features/admin/format'

const METHOD_TEXT = { OBJECTIVE: 'objective marks', REVIEWER: 'reviewer marks' } as const

type WhyInput = Pick<
  RecommendationItem,
  'smoothed_score' | 'method' | 'evidence_count' | 'focus_question_type' | 'label'
>

/** The plain-language "why", built only from numbers the server returned (or stored). */
export function whyText(item: WhyInput): string {
  if (item.method === null) {
    return 'This topic is in the syllabus and you have no marked practice on it yet.'
  }
  const questions = `${item.evidence_count} ${item.evidence_count === 1 ? 'question' : 'questions'}`
  const type = item.focus_question_type ? `${titleCase(item.focus_question_type)} ` : ''
  if (item.label === 'INSUFFICIENT_EVIDENCE') {
    return `You have ${questions} with ${type}${METHOD_TEXT[item.method]} here. We need at least 3 before judging this topic.`
  }
  return `Your latest ${type}${METHOD_TEXT[item.method]} on ${questions} suggest this topic is worth revisiting. Try one example, then practise again.`
}
