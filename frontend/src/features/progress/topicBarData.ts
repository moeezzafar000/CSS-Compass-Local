import type { TopicLabel, TopicRow } from '@/api/analytics'
import { label } from '@/features/admin/format'

export const NEEDED = 3
export const HATCH_ID = 'topic-hatch'

// Blue, amber and violet rather than red and green; every bar also carries its label as text.
export const LABEL_FILLS: Record<TopicLabel, string> = {
  NEEDS_PRACTICE: 'var(--chart-3)',
  DEVELOPING: 'var(--chart-4)',
  STRONG: 'var(--chart-1)',
  INSUFFICIENT_EVIDENCE: `url(#${HATCH_ID})`,
}

export function topicBars(rows: TopicRow[]) {
  return rows.map((row) => {
    const insufficient = row.label === 'INSUFFICIENT_EVIDENCE'
    const questions = `${row.distinct_questions} distinct question${row.distinct_questions === 1 ? '' : 's'}`
    return {
      key: `${row.topic_id}-${row.method}`,
      name: `${row.name} (${label(row.method)})`,
      pct: row.pct ?? undefined,
      fill: LABEL_FILLS[row.label],
      insufficient,
      status: insufficient
        ? `${row.distinct_questions} of ${NEEDED} questions needed`
        : `${label(row.label)}: ${row.pct}% from ${questions}`,
      detail: `${questions}, ${row.attempts} scored answers`,
    }
  })
}

/** Axis labels for every chart: the Aspirant chart-label colour at 12px. */
export const AXIS_TICK = { fill: 'var(--chart-label)', fontSize: 12 }
