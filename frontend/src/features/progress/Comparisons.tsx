import { useState } from 'react'
import type { MyAnalytics } from '@/api/analytics'
import { useSubjects } from '@/features/materials/useMaterials'
import { ChartCard } from './ChartCard'
const options = ['Objective', 'AI · Guided', 'AI · Prompt only', 'Reviewer']
export function Comparisons({ data }: { data: MyAnalytics }) {
  const subjects = useSubjects()
  const [choice, setChoice] = useState<number | null>(null)
  const rows = (data.by_subject ?? []).map(({ subject_id, by_method: m }) => ({
    id: subject_id,
    name: subjects.data?.find((s) => s.id === subject_id)?.name ?? 'Subject unavailable',
    values: [m.objective.pct, m.guided?.pct, m.prompt?.pct, m.reviewer.mean_pct],
    counts: [m.objective.attempted, m.guided?.count, m.prompt?.count, m.reviewer.reviewed],
  }))
  const first = options.findIndex((_, i) => rows.some((r) => r.values[i] != null))
  const method = choice ?? Math.max(0, first)
  const shown = rows
    .filter((r) => r.values[method] != null)
    .sort((a, b) => Number(b.values[method]) - Number(a.values[method]))
  return (
    <ChartCard title="Subject comparison">
      <select
        className="w-full rounded-lg border border-edge bg-surface px-3 py-2 text-sm"
        aria-label="Compare marks by method"
        value={method}
        onChange={(e) => setChoice(Number(e.target.value))}
      >
        {options.map((o, i) => (
          <option key={o} value={i}>
            {o}
          </option>
        ))}
      </select>
      {shown.length === 0 && (
        <p className="text-sm text-muted">No scores for this method in the selected results.</p>
      )}
      {shown.map((r) => (
        <div key={r.id} className="space-y-1">
          <div className="flex justify-between gap-3 text-sm font-medium">
            <span>{r.name}</span>
            <strong>{r.values[method]}%</strong>
          </div>
          <div className="h-2 rounded-full bg-sage">
            <div
              className="h-full rounded-full"
              style={{
                width: r.values[method] + '%',
                background: 'var(--chart-' + [1, 4, 5, 3][method] + ')',
              }}
            />
          </div>
          <p className="text-xs text-muted">
            {r.counts[method]} scored {r.counts[method] === 1 ? 'answer' : 'answers'}
          </p>
        </div>
      ))}
    </ChartCard>
  )
}
