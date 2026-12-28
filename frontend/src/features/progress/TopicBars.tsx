import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import type { TopicRow } from '@/api/analytics'

import { ChartCard } from './ChartCard'
import { AXIS_TICK, HATCH_ID, topicBars } from './topicBarData'

const NOTE =
  'Bars show the plain mean of the latest mark on up to 5 recent distinct questions. ' +
  'The label uses a smoothed score, (1 + sum) / (2 + n), and needs 3 distinct questions.'

type Bars = ReturnType<typeof topicBars>

function Details({ active, payload }: { active?: boolean; payload?: { payload: Bars[number] }[] }) {
  if (!active || !payload?.length) return null
  const bar = payload[0].payload
  return (
    <div className="max-w-xs rounded-md border border-edge bg-surface p-2 text-xs">
      <p className="font-medium">{bar.name}</p>
      <p>{bar.status}</p>
      <p>{bar.detail}</p>
      <p className="mt-1 text-muted">{NOTE}</p>
    </div>
  )
}

export function TopicBars({ rows }: { rows: TopicRow[] }) {
  const bars = topicBars(rows)
  return (
    <ChartCard title={`Topics: % of marks, objective and reviewer apart (${rows.length} rows)`}>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">No marked topic answers yet.</p>
      ) : (
        <>
          <div style={{ height: 48 + bars.length * 40 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} layout="vertical" margin={{ left: 8, right: 16 }}>
                <defs>
                  <pattern
                    id={HATCH_ID}
                    width="6"
                    height="6"
                    patternUnits="userSpaceOnUse"
                    patternTransform="rotate(45)"
                  >
                    <rect width="6" height="6" fill="var(--chart-track)" />
                    <rect width="2" height="6" fill="var(--chart-2)" />
                  </pattern>
                </defs>
                <XAxis type="number" domain={[0, 100]} unit="%" tick={AXIS_TICK} />
                <YAxis type="category" dataKey="name" width={180} tick={AXIS_TICK} />
                <Tooltip content={<Details />} />
                <Bar dataKey="pct" isAnimationActive={false}>
                  {bars.map((bar) => (
                    <Cell key={bar.key} fill={bar.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul className="space-y-1 text-sm">
            {bars.map((bar) => (
              <li key={bar.key} className={bar.insufficient ? 'text-muted' : 'text-ink'}>
                <span className="font-medium">{bar.name}</span>: {bar.status}
              </li>
            ))}
          </ul>
          <p className="text-xs text-muted">{NOTE}</p>
        </>
      )}
    </ChartCard>
  )
}
