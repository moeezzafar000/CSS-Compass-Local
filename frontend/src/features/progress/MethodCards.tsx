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
      {value !== null && (
        <div aria-hidden="true" className="my-3 h-1.5 rounded-full bg-[var(--chart-track)]">
          <div
            className="h-full rounded-full"
            style={{ width: value + '%', background: 'var(--chart-' + tone + ')' }}
          />
        </div>
      )}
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
  const writing = Boolean(guided?.count || prompt?.count)
  const noScores = !writing && !objective.attempted && !reviewer.reviewed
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
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(145px,100%),1fr))] gap-3">
        {(noScores || objective.attempted > 0) && (
          <Metric
            title="Objective marks"
            tone={1}
            value={objective.pct}
            detail={objective.correct + ' of ' + objective.attempted + ' answers fully correct'}
          />
        )}
        {guided && guided.count > 0 && (
          <Metric
            title="AI · Guided writing"
            tone={4}
            value={guided.pct}
            detail={estimate(guided)}
          />
        )}
        {prompt && prompt.count > 0 && (
          <Metric title="AI · Prompt only" tone={5} value={prompt.pct} detail={estimate(prompt)} />
        )}
        {(noScores || reviewer.reviewed > 0 || reviewer.pending > 0) && (
          <Metric
            title="Reviewer marks"
            tone={3}
            value={reviewer.mean_pct}
            detail={reviewer.reviewed + ' reviewed · ' + reviewer.pending + ' pending'}
          />
        )}
      </div>
      {writing && (
        <p className="text-[13px] text-muted">
          Writing scores are practice estimates. Guided writing uses a rubric. Prompt-only estimates
          are capped at 80%.
        </p>
      )}
    </div>
  )
}
