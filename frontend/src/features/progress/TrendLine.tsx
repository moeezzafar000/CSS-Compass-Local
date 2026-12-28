import { useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { TrendPoint } from '@/api/analytics'
import { ChartCard } from './ChartCard'
import { AXIS_TICK } from './topicBarData'
import { trendRows } from './trendData'

const series = [
  { id: 'OBJECTIVE', name: 'Objective', color: 'var(--chart-1)' },
  { id: 'SEMANTIC', name: 'AI · Guided', color: 'var(--chart-4)' },
  { id: 'PROMPT', name: 'AI · Prompt only', color: 'var(--chart-5)' },
  { id: 'REVIEWER', name: 'Reviewer', color: 'var(--chart-3)' },
] as const
const date = (week: string) =>
  new Date(week + 'T00:00:00Z').toLocaleDateString('en-GB', {
    year: '2-digit',
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  })
export function TrendLine({ points }: { points: TrendPoint[] }) {
  const [selection, setSelection] = useState('')
  const available = series.filter((s) => points.some((p) => p.method_family === s.id))
  const active = available.some((s) => s.id === selection) ? selection : ''
  const shown = points.filter((p) => !active || p.method_family === active)
  const rows = trendRows(shown)
  const displayed = available.filter((s) => !active || active === s.id)
  const recent = displayed.map((method) => {
    const history = shown.filter((p) => p.method_family === method.id)
    const latest = history[history.length - 1]
    const prior = history[history.length - 2]
    const change =
      prior && !latest.config_note && !prior.config_note
        ? Math.round((latest.pct - prior.pct) * 100) / 100
        : null
    return { method, latest, prior, change }
  })
  return (
    <ChartCard title="Weekly performance">
      {!points.length ? (
        <p className="text-sm text-muted">No marked answers yet.</p>
      ) : (
        <>
          {available.length > 1 && rows.length > 1 && (
            <div className="flex flex-wrap gap-2">
              {available.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  aria-pressed={active === s.id}
                  className="flex items-center gap-2 rounded-full border border-line px-3 py-2 text-sm hover:bg-sage aria-pressed:border-action aria-pressed:bg-sage"
                  onClick={() => setSelection(active === s.id ? '' : s.id)}
                >
                  <span className="size-2 rounded-full" style={{ background: s.color }} />
                  {s.name}
                </button>
              ))}
            </div>
          )}
          {rows.length > 1 && (
            <div className="h-56 min-w-0 overflow-hidden">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={rows} margin={{ top: 10, right: 24, bottom: 4 }}>
                  <CartesianGrid
                    vertical={false}
                    stroke="var(--border-subtle)"
                    strokeDasharray="4 4"
                  />
                  <XAxis
                    dataKey="week"
                    tickFormatter={date}
                    tick={AXIS_TICK}
                    minTickGap={28}
                    tickLine={false}
                    axisLine={false}
                    dy={8}
                    padding={{ left: 14, right: 14 }}
                  />
                  <YAxis
                    width={46}
                    domain={[0, 100]}
                    ticks={[0, 25, 50, 75, 100]}
                    unit="%"
                    tick={AXIS_TICK}
                    tickLine={false}
                    axisLine={false}
                  />
                  <Tooltip
                    content={({ active: over, label }) =>
                      over && label ? (
                        <div className="rounded-lg border border-line bg-surface p-3 text-sm shadow-sm">
                          Week of {label}
                          {shown
                            .filter((p) => p.week === label)
                            .map((p) => (
                              <p key={p.method_family}>
                                {series.find((s) => s.id === p.method_family)?.name} · {p.pct}% (
                                {p.n})
                              </p>
                            ))}
                        </div>
                      ) : null
                    }
                  />
                  {available
                    .filter((s) => !active || active === s.id)
                    .map((s, i) => (
                      <Line
                        key={s.id}
                        dataKey={s.id}
                        name={s.name}
                        stroke={s.color}
                        strokeWidth={3}
                        strokeDasharray={i % 2 ? '7 4' : undefined}
                        dot={{ r: 6 - i, strokeWidth: 2, fill: 'var(--bg-surface)' }}
                        activeDot={{ r: 7 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          <ul className="space-y-3">
            {recent.map(({ method, latest, prior, change }) => (
              <li key={method.id} className="space-y-1">
                <div className="flex flex-wrap justify-between gap-2 text-sm">
                  <span className="font-medium">{method.name}</span>
                  <strong className="tabular-nums">{latest.pct}%</strong>
                </div>
                {rows.length === 1 && (
                  <div aria-hidden="true" className="h-2 rounded-full bg-[var(--chart-track)]">
                    <div
                      className="h-full rounded-full"
                      style={{ width: latest.pct + '%', background: method.color }}
                    />
                  </div>
                )}
                <p className="text-xs text-muted">
                  Week of {date(latest.week)} · {latest.n} {latest.n === 1 ? 'answer' : 'answers'}
                  {change !== null
                    ? ' · ' +
                      (change > 0 ? '+' : '') +
                      change +
                      ' percentage points since ' +
                      date(prior.week)
                    : latest.config_note || prior?.config_note
                      ? ' · Rubric changed. Compare with care.'
                      : ''}
                </p>
              </li>
            ))}
          </ul>
          <p className="text-[13px] text-muted">
            {rows.length === 1
              ? 'One recorded week. A second week will show change.'
              : 'Weeks start on Monday in Pakistan. Gaps indicate missing scores.'}{' '}
            {available.length > 1 &&
              (active ? (
                <button className="underline" type="button" onClick={() => setSelection('')}>
                  Show all methods
                </button>
              ) : rows.length > 1 ? (
                'Select a method to isolate it.'
              ) : (
                ''
              ))}
          </p>
          <details>
            <summary className="cursor-pointer text-sm font-medium">
              Weekly scores and answer counts
            </summary>
            <ul className="max-h-64 overflow-y-auto text-sm">
              {shown.map((p) => (
                <li className="border-b border-line py-2" key={p.week + p.method_family}>
                  Week of {p.week}, {series.find((s) => s.id === p.method_family)?.name} · {p.pct}%
                  from {p.n} {p.n === 1 ? 'answer' : 'answers'}
                  {p.config_note ? ' (the marking rubric changed)' : ''}
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </ChartCard>
  )
}
