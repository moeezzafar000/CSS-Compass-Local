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
    return 'You have no marked practice on it yet from objective questions or a reviewer. This suggestion follows syllabus order. Read the material and recall the main idea without looking.'
  }
  const questions = `${item.evidence_count} ${item.evidence_count === 1 ? 'question' : 'questions'}`
  const type = item.focus_question_type ? `${titleCase(item.focus_question_type)} ` : ''
  if (item.label === 'INSUFFICIENT_EVIDENCE') {
    return `You have ${questions} with ${type}${METHOD_TEXT[item.method]} here. Try another distinct question. A topic label needs three.`
  }
  if (item.label === 'STRONG')
    return 'You have a strong record here. Test recall with a fresh question.'
  if (item.label === 'DEVELOPING')
    return (
      'Your ' +
      METHOD_TEXT[item.method] +
      ' across ' +
      questions +
      ' show developing understanding. Review one missed point and apply it to a new question.'
    )
  return `Your latest ${type}${METHOD_TEXT[item.method]} on ${questions} suggest this topic is worth revisiting. Try one example, then practise again.`
}
