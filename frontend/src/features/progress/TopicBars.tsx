import { useState } from 'react'
import type { TopicRow } from '@/api/analytics'
import { ChartCard } from './ChartCard'
import { HATCH_ID, topicBars } from './topicBarData'

export function TopicBars({ rows }: { rows: TopicRow[] }) {
  const [view, setView] = useState('')
  const bars = topicBars(
    rows
      .filter((r) => !view || r.label === view)
      .sort(
        (a, b) =>
          Number(a.label === 'INSUFFICIENT_EVIDENCE') -
            Number(b.label === 'INSUFFICIENT_EVIDENCE') || (a.pct ?? 0) - (b.pct ?? 0),
      ),
  )
  return (
    <ChartCard title="Strengths and weaknesses">
      <select
        aria-label="Topic performance"
        value={view}
        onChange={(e) => setView(e.target.value)}
        className="w-full rounded-lg border border-edge bg-surface px-3 py-2 text-sm"
      >
        <option value="">All topics with evidence</option>
        <option value="STRONG">Strong</option>
        <option value="NEEDS_PRACTICE">Areas to revisit</option>
        <option value="DEVELOPING">Developing</option>
        <option value="INSUFFICIENT_EVIDENCE">Building evidence</option>
      </select>
      {!bars.length && (
        <p className="text-sm text-muted">
          {view ? 'No topics in this category.' : 'No marked topic answers yet.'}
        </p>
      )}
      <svg width="0" height="0" aria-hidden="true" className="absolute">
        <defs>
          <pattern
            id={HATCH_ID}
            width="6"
            height="6"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="2" height="6" fill="var(--chart-2)" />
          </pattern>
        </defs>
      </svg>
      <ul className="max-h-80 space-y-4 overflow-y-auto text-sm">
        {bars.map((bar) => (
          <li key={bar.key} title={bar.detail}>
            <span className="font-medium">{bar.name}</span>: {bar.status}
            <svg className="mt-2 h-2 w-full rounded-full" aria-hidden="true">
              <rect width="100%" height="100%" fill="var(--chart-track)" />
              <rect
                width={(bar.insufficient ? 0 : (bar.pct ?? 0)) + '%'}
                height="100%"
                fill={bar.fill}
              />
            </svg>
          </li>
        ))}
      </ul>
      <p className="text-[13px] text-muted">
        Topic labels need three distinct questions. Bars average the latest marks on up to five
        distinct questions. Labels use a smoothed average of objective or reviewer marks.
      </p>
    </ChartCard>
  )
}
