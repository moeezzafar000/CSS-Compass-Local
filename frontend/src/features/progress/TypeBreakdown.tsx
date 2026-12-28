import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import type { TypeRow } from '@/api/analytics'
import { label } from '@/features/admin/format'

import { ChartCard } from './ChartCard'
import { AXIS_TICK } from './topicBarData'

const METHODS = {
  OBJECTIVE: 'Objective',
  REVIEWER: 'Reviewer',
  SEMANTIC: 'Guided AI',
  PROMPT: 'Prompt AI',
}

/** Counts of answers. Awaiting review is its own series: it is activity, not a score. */
export function TypeBreakdown({ rows }: { rows: TypeRow[] }) {
  const bars = rows.map((row) => ({
    ...row,
    name: `${label(row.question_type)} (${METHODS[row.method_family]})`,
  }))
  const total = rows.reduce((sum, row) => sum + row.attempts, 0)
  return (
    <ChartCard title={`Question types: number of answers (${total} answers)`}>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">No answers yet.</p>
      ) : (
        <>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars}>
                <XAxis dataKey="name" tick={AXIS_TICK} stroke="var(--border-functional)" />
                <YAxis allowDecimals={false} tick={AXIS_TICK} stroke="var(--border-functional)" />
                <Tooltip />
                <Legend />
                <Bar
                  dataKey="scored"
                  name="Scored"
                  fill="var(--chart-1)"
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="awaiting_review"
                  name="Awaiting review"
                  fill="var(--chart-2)"
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul className="space-y-1 text-sm">
            {bars.map((row) => (
              <li key={row.name}>
                <span className="font-medium">{row.name}</span>: {row.attempts} answers,{' '}
                {row.scored} scored, {row.awaiting_review} awaiting review
                {row.pct === null ? '' : `, ${row.pct}% of marks`}
              </li>
            ))}
          </ul>
        </>
      )}
    </ChartCard>
  )
}
