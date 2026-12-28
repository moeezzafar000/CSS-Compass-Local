import { useSearchParams } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { Pager } from '@/features/admin/Pager'

import { Breadcrumb } from './Breadcrumb'
import { lectureErrorMessage } from './errors'
import { LectureCard } from './LectureCard'
import { Tabs } from './Tabs'
import { PAGE_SIZE, useLectureList, useSubjectTabs } from './useLectures'

const PANEL = 'lecture-list'

/** VID-01: published lectures, one tab per subject. The subject and page live in the address. */
export function LecturesPage() {
  const [params, setParams] = useSearchParams()
  const subject = params.get('subject') ?? ''
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)

  const tabsQuery = useSubjectTabs()
  const list = useLectureList({ subject_id: subject || undefined, page })
  const subjects = tabsQuery.data ?? []
  const subjectName = subjects.find((tab) => tab.id === subject)?.name

  function update(name: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set(name, value)
      else next.delete(name)
      if (name !== 'page') next.delete('page')
      return next
    })
  }

  return (
    <AppShell>
      <Breadcrumb
        crumbs={[
          { label: 'Library' },
          { label: 'Lectures', to: '/lectures' },
          { label: subjectName ?? 'All subjects' },
        ]}
      />
      <PageHeader
        title="Lectures"
        description="Choose a subject and play a lecture here or open it directly on YouTube."
      />
      {subjects.length > 0 && (
        <Tabs
          label="Subjects"
          panelId={PANEL}
          selected={subject}
          onSelect={(id) => update('subject', id)}
          tabs={[{ id: '', label: 'All' }, ...subjects.map((s) => ({ id: s.id, label: s.name }))]}
        />
      )}
      <div
        id={PANEL}
        role="tabpanel"
        aria-labelledby={`tab-${subject || 'all'}`}
        className="space-y-6"
      >
        {list.isPending && (
          <div role="status">
            <span className="sr-only">Loading…</span>
            <div className="h-64 animate-pulse rounded-lg bg-sage" />
          </div>
        )}
        {list.isError && (
          <div className="space-y-2">
            <Alert tone="error">{lectureErrorMessage(list.error)}</Alert>
            <Button variant="secondary" onClick={() => void list.refetch()}>
              Retry
            </Button>
          </div>
        )}
        {list.data && list.data.items.length === 0 && (
          <p className="text-muted">
            {subject ? 'No lectures for this subject yet.' : 'No lectures have been published yet.'}
          </p>
        )}
        {list.data && list.data.items.length > 0 && (
          <>
            <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {list.data.items.map((lecture) => (
                <LectureCard key={lecture.id} lecture={lecture} />
              ))}
            </ul>
            {list.data.total > PAGE_SIZE && (
              <Pager
                page={page}
                pageSize={PAGE_SIZE}
                total={list.data.total}
                onPage={(next) => update('page', next > 1 ? String(next) : '')}
              />
            )}
          </>
        )}
      </div>
    </AppShell>
  )
}
