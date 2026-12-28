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
    return <p className="text-muted">Complete a practice set to see your progress.</p>
  }
  return (
    <>
      <MethodCards data={data.by_method} />
      <TopicBars rows={data.by_topic} />
      <TypeBreakdown rows={data.by_type} />
      <TrendLine points={data.over_time} />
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
    <AppShell width="max-w-4xl">
      <PageHeader overline="Your progress" title="My progress" />
      <div className="space-y-4">
        <NextActionCard />
        <SubjectProgress />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
        {query.isPending && <Loading />}
        {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
        {query.isSuccess && <Results data={query.data} />}
      </div>
    </AppShell>
  )
}
