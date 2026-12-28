import {
  Legend,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import type { TrendPoint } from '@/api/analytics'

import { ChartCard } from './ChartCard'
import { AXIS_TICK } from './topicBarData'
import { trendRows } from './trendData'

const SERIES = [
  { family: 'OBJECTIVE', name: 'Objective', colour: 'var(--chart-1)', dash: undefined },
  { family: 'REVIEWER', name: 'Reviewer', colour: 'var(--chart-3)', dash: '6 3' },
] as const

export function TrendLine({ points }: { points: TrendPoint[] }) {
  const total = points.reduce((sum, point) => sum + point.n, 0)
  const changed = points.filter((point) => Boolean(point.config_note))
  return (
    <ChartCard title={`Weekly trend: % of marks by method (${total} scored answers)`}>
      {points.length === 0 ? (
        <p className="text-sm text-muted">No marked answers yet.</p>
      ) : (
        <>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendRows(points)} margin={{ top: 8, right: 16 }}>
                <XAxis dataKey="week" tick={AXIS_TICK} stroke="var(--border-functional)" />
                <YAxis
                  domain={[0, 100]}
                  unit="%"
                  tick={AXIS_TICK}
                  stroke="var(--border-functional)"
                />
                <Tooltip />
                <Legend />
                {SERIES.map((series) => (
                  <Line
                    key={series.family}
                    dataKey={series.family}
                    name={series.name}
                    stroke={series.colour}
                    strokeDasharray={series.dash}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                ))}
                {changed.map((point) => (
                  <ReferenceDot
                    key={`${point.week}-${point.method_family}`}
                    x={point.week}
                    y={point.pct}
                    r={8}
                    fill="none"
                    stroke="var(--chart-label)"
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <ul className="space-y-1 text-sm">
            {points.map((point) => (
              <li key={`${point.week}-${point.method_family}`}>
                Week of {point.week},{' '}
                {point.method_family === 'OBJECTIVE' ? 'objective' : 'reviewer'}: {point.pct}% from{' '}
                {point.n} {point.n === 1 ? 'answer' : 'answers'}
                {point.config_note ? ' (the marking rubric changed)' : ''}
              </li>
            ))}
          </ul>
        </>
      )}
    </ChartCard>
  )
}
