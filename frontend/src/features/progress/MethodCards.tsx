import type { ByMethod } from '@/api/analytics'

import { ChartCard } from './ChartCard'

const NO_DATA = 'No data yet'

function Card({ title, value, details }: { title: string; value: string; details: string[] }) {
  return (
    <ChartCard title={title}>
      <p className="font-display text-4xl text-heading">{value}</p>
      {details.map((line) => (
        <p key={line} className="text-sm text-muted">
          {line}
        </p>
      ))}
    </ChartCard>
  )
}

/** Three methods, three cards. They are never combined into one number (BR-08). */
export function MethodCards({ data }: { data: ByMethod }) {
  const { objective, reviewer } = data
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Card
        title="Objective marks"
        value={objective.pct === null ? NO_DATA : `${objective.pct}%`}
        details={[
          `${objective.correct} of ${objective.attempted} answers fully correct`,
          `Scale: ${objective.scale}`,
        ]}
      />
      <Card
        title="Reviewer marks"
        value={reviewer.mean_pct === null ? NO_DATA : `${reviewer.mean_pct}%`}
        details={[
          `${reviewer.reviewed} reviewed, ${reviewer.pending} awaiting review`,
          `Scale: ${reviewer.scale}`,
        ]}
      />
    </div>
  )
}
