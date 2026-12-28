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
  return (
    <>
      <MethodCards data={data.by_method} answers={data.answers} attempts={data.attempts} />
      <TrendLine points={data.over_time} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Comparisons data={data} />
        <TopicBars rows={data.by_topic} />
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
  const query = useMyAnalytics({ ...filters, subject_id: subject || undefined })

  return (
    <AppShell>
      <PageHeader overline="Practice analytics" title="My progress" />
      <div className="space-y-4">
        <section className="rounded-xl border border-line bg-surface p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <p className="eyebrow">Results · Pakistan time</p>
            <div className="period-options flex flex-wrap gap-1">
              {[7, 30, 90].map((days) => (
                <Button
                  key={days}
                  variant="ghost"
                  onClick={() => {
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
              onChange={(next) => setFilters({ ...filters, ...next })}
            />
          </div>
        </section>
        {query.isPending && <Loading />}
        {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
        {query.isSuccess && <Results data={query.data} />}
        <div className="pt-4">
          <p className="eyebrow">All time · All subjects</p>
          <p className="text-sm text-muted">
            Your next step and library activity use your full history.
          </p>
        </div>
        <NextActionCard />
        <SubjectProgress />
      </div>
    </AppShell>
  )
}
