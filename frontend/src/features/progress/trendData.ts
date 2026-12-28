import type { TrendPoint } from '@/api/analytics'

export interface TrendRow {
  week: string
  OBJECTIVE?: number
  REVIEWER?: number
  SEMANTIC?: number
  PROMPT?: number
}

const WEEK_MS = 7 * 24 * 60 * 60 * 1000

/**
 * One row per week from the first to the last point. A week or method with no marks has no
 * value, so the line breaks there instead of dropping to 0 or joining across the gap.
 */
export function trendRows(points: TrendPoint[]): TrendRow[] {
  if (points.length === 0) return []
  const times = points.map((point) => Date.parse(`${point.week}T00:00:00Z`))
  const first = Math.min(...times)
  const last = Math.max(...times)
  const rows = new Map<string, TrendRow>()
  for (let time = first; time <= last; time += WEEK_MS) {
    const week = new Date(time).toISOString().slice(0, 10)
    rows.set(week, { week })
  }
  for (const point of points) {
    const row = rows.get(point.week)
    if (row) row[point.method_family] = point.pct
  }
  return [...rows.values()]
}
