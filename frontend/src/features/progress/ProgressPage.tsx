import { Button, ButtonLink } from '@/components/ui/Button'
import { Comparisons } from './Comparisons'
import { useState } from 'react'
import { QUESTION_TYPES } from '@/api/admin'
import type { MyAnalytics, MyFilters } from '@/api/analytics'
import { AppShell } from '@/components/layout/AppShell'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { choices } from '@/features/admin/format'
import { useSubjects } from '@/features/materials/useMaterials'

import { DateRangeFields } from './DateRangeFields'
import { Failed, Loading } from './LoadStates'
import { MethodCards } from './MethodCards'
import { NextActionCard } from './NextActionCard'
import { SubjectProgress } from './SubjectProgress'
import { TopicBars } from './TopicBars'
import { TrendLine } from './TrendLine'
import { TypeBreakdown } from './TypeBreakdown'
import { useMyAnalytics } from './useAnalytics'

function Results({ data }: { data: MyAnalytics }) {
  if (data.empty) {
    return (
      <section className="panel space-y-4">
        <h2>Your first result starts the chart</h2>
        <p className="text-muted">Complete a practice set to see your progress.</p>
        <ButtonLink to="/practice">Start practice</ButtonLink>
      </section>
    )
  }
  if (data.answers === 0)
    return (
      <p role="status" className="panel">
        No completed practice matches these filters. Widen the dates or reset the filters.
      </p>
    )
  const focus = data.by_topic
    .filter(
      (row) => row.label === 'NEEDS_PRACTICE' && row.distinct_questions >= 3 && row.pct !== null,
    )
    .sort((a, b) => Number(a.pct) - Number(b.pct))[0]
  return (
    <>
      <MethodCards data={data.by_method} answers={data.answers} attempts={data.attempts} />
      {focus && (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-sage p-5">
          <div>
            <p className="eyebrow">Revisit first</p>
            <h2 className="mt-1 text-xl">{focus.name}</h2>
            <p className="text-sm">
              {focus.pct}% across {focus.distinct_questions} distinct questions ·{' '}
              {focus.method === 'OBJECTIVE' ? 'Objective' : 'Reviewer'} marks
            </p>
          </div>
          <ButtonLink to={'/study/search?topic=' + focus.topic_id}>Review topic</ButtonLink>
        </section>
      )}
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <TrendLine points={data.over_time} />
        <NextActionCard />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        {data.by_topic.length > 0 && <TopicBars rows={data.by_topic} />}
        {(data.by_subject?.length ?? 0) > 1 && <Comparisons data={data} />}
        {data.by_topic.length === 0 && (
          <p className="panel text-sm text-muted">
            Topic strengths use objective and reviewer marks. Writing estimates stay separate.
            Answer three different questions in a topic to build evidence.
          </p>
        )}
      </div>
      <details className="panel">
        <summary className="cursor-pointer font-semibold">
          Question types and pending reviews
        </summary>
        <TypeBreakdown rows={data.by_type} />
      </details>
    </>
  )
}

/** SCR-05: the student's own progress (API-21). */
export function ProgressPage() {
  const [filters, setFilters] = useState<MyFilters>({})
  const [subject, setSubject] = useState('')
  const subjects = useSubjects()
  const invalid = Boolean(filters.from && filters.to && filters.from > filters.to)
  const query = useMyAnalytics({ ...filters, subject_id: subject || undefined }, !invalid)
  const [period, setPeriod] = useState(0)

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
        <PageHeader overline="Practice" title="My progress" />
        <ButtonLink variant="secondary" to="/practice/history">
          View attempts
        </ButtonLink>
      </div>
      <div className="space-y-4">
        <section className="rounded-xl border border-line bg-surface p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <p className="eyebrow">Results · Pakistan time</p>
            <div className="period-options flex flex-wrap gap-1">
              {[7, 30, 90].map((days) => (
                <Button
                  key={days}
                  variant={period === days ? 'primary' : 'ghost'}
                  aria-pressed={period === days}
                  onClick={() => {
                    setPeriod(days)
                    const today = Date.now() + 5 * 3600000
                    setFilters({
                      ...filters,
                      from: new Date(today - (days - 1) * 86400000).toISOString().slice(0, 10),
                      to: new Date(today).toISOString().slice(0, 10),
                    })
                  }}
                >
                  {days} days
                </Button>
              ))}
              <Button
                variant="secondary"
                onClick={() => {
                  setPeriod(0)
                  setSubject('')
                  setFilters({})
                }}
              >
                Reset
              </Button>
            </div>
          </div>
          <div className="result-filters grid grid-cols-2 gap-3 xl:grid-cols-4">
            <SelectField
              label="Subject"
              value={subject}
              options={[
                { value: '', label: 'All subjects' },
                ...(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name })),
              ]}
              error={subjects.isError ? 'The subject list could not be loaded.' : undefined}
              onChange={(e) => setSubject(e.target.value)}
            />
            <SelectField
              label="Question type"
              value={filters.question_type ?? ''}
              options={choices(QUESTION_TYPES, 'All types')}
              onChange={(e) => setFilters({ ...filters, question_type: e.target.value })}
            />
            <DateRangeFields
              value={filters}
              onChange={(next) => {
                setPeriod(0)
                setFilters({ ...filters, ...next })
              }}
            />
          </div>
        </section>
        {invalid && (
          <p role="alert" className="panel text-error">
            Choose an end date on or after the start date.
          </p>
        )}
        {!invalid && query.isPending && <Loading />}
        {!invalid && query.isError && (
          <Failed error={query.error} onRetry={() => query.refetch()} />
        )}
        {!invalid && query.isSuccess && (
          <>
            <Results data={query.data} />
            {(query.data.empty || query.data.answers === 0) && <NextActionCard />}
          </>
        )}
        <p className="eyebrow pt-4">Library and practice activity · All time</p>
        <SubjectProgress />
      </div>
    </AppShell>
  )
}
