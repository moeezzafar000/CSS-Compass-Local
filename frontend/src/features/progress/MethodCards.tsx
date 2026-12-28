import type { ByMethod, WritingTotals } from '@/api/analytics'

function Metric({
  title,
  value,
  detail,
  tone,
}: {
  title: string
  value: number | null
  detail: string
  tone: number
}) {
  return (
    <section className="score-metric min-w-0 rounded-xl border border-line bg-surface px-4 py-4">
      <h2 className="flex items-center gap-2 font-sans text-sm font-semibold">
        <span
          className="size-2 shrink-0 rounded-full"
          style={{ background: 'var(--chart-' + tone + ')' }}
        />
        {title}
      </h2>
      <p className="score-value my-2 text-2xl font-semibold tracking-tight text-heading tabular-nums">
        {value === null ? 'No data yet' : value + '%'}
      </p>
      <p className="text-[13px] text-muted">{detail}</p>
    </section>
  )
}
function estimate(row: WritingTotals) {
  return row.count
    ? row.earned +
        ' / ' +
        row.possible +
        ' marks · ' +
        row.count +
        (row.count === 1 ? ' answer' : ' answers')
    : 'No scored writing yet'
}
export function MethodCards({
  data,
  attempts,
  answers,
}: {
  data: ByMethod
  attempts?: number
  answers?: number
}) {
  const { objective, reviewer, guided, prompt } = data
  return (
    <div className="space-y-3">
      {attempts !== undefined && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2>Completed practice</h2>
          <p className="font-medium tabular-nums">
            {attempts} {attempts === 1 ? 'attempt' : 'attempts'} · {answers}{' '}
            {answers === 1 ? 'answer' : 'answers'}
          </p>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Metric
          title="Objective marks"
          tone={1}
          value={objective.pct}
          detail={objective.correct + ' of ' + objective.attempted + ' answers fully correct'}
        />
        {guided && (
          <Metric
            title="AI · Guided writing"
            tone={4}
            value={guided.pct}
            detail={estimate(guided)}
          />
        )}
        {prompt && (
          <Metric title="AI · Prompt only" tone={5} value={prompt.pct} detail={estimate(prompt)} />
        )}
        <Metric
          title="Reviewer marks"
          tone={3}
          value={reviewer.mean_pct}
          detail={reviewer.reviewed + ' reviewed · ' + reviewer.pending + ' pending'}
        />
      </div>
      {guided && (
        <p className="text-[13px] text-muted">
          Each percentage uses marks earned out of marks available for that method. Guided estimates
          use a rubric. Prompt-only estimates are capped at 80%.
        </p>
      )}
    </div>
  )
}
