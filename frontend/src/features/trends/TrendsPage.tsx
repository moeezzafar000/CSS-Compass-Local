import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'

import { getSubjects } from '@/api/materials'
import { getTrends } from '@/api/trends'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { PageHeader } from '@/components/ui/PageHeader'
import { Failed, Loading } from '@/features/progress/LoadStates'
import { Tabs } from '@/features/lectures/Tabs'

import { TrendsView } from './TrendsView'

const PANEL = 'trends-panel'

/** TRN-01 Past-paper trends (API-22). History only, never a forecast. */
export function TrendsPage() {
  const [params, setParams] = useSearchParams()
  const subjects = useQuery({
    queryKey: ['subjects'],
    queryFn: ({ signal }) => getSubjects(signal),
  })
  const list = subjects.data ?? []
  const subject = list.find((s) => s.id === params.get('subject')) ?? list[0]
  const trends = useQuery({
    queryKey: ['trends', subject?.id],
    queryFn: ({ signal }) => getTrends(subject!.id, signal),
    enabled: Boolean(subject),
  })

  return (
    <AppShell>
      <PageHeader
        overline="Study"
        title="Past-paper trends"
        description="How often each topic appeared in past CSS papers. This shows history only. It does not predict what will appear next."
      />
      {subjects.isError && (
        <Failed error={subjects.error} onRetry={() => void subjects.refetch()} />
      )}
      {subjects.isPending && <Loading />}
      {subject && (
        <>
          <Tabs
            label="Subjects"
            tabs={list.map((s) => ({ id: s.id, label: s.name }))}
            selected={subject.id}
            onSelect={(id) => setParams({ subject: id })}
            panelId={PANEL}
          />
          <div id={PANEL} role="tabpanel" aria-label={subject.name} className="space-y-6">
            {trends.isPending && <Loading />}
            {trends.isError && (
              <Failed error={trends.error} onRetry={() => void trends.refetch()} />
            )}
            {trends.data && <TrendsView subject={subject.name} trends={trends.data} />}
          </div>
        </>
      )}
      {subjects.isSuccess && list.length === 0 && (
        <Alert tone="info">No subjects are published yet.</Alert>
      )}
    </AppShell>
  )
}
