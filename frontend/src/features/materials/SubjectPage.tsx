import { Link, useParams } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { ButtonLink } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { Tabs } from '@/features/lectures/Tabs'
import { TopicLectures } from '@/features/lectures/TopicLectures'

import { materialErrorMessage } from './errors'
import { ResourceList } from './ResourceList'
import { useListParams } from './useListParams'
import { useMaterialList, useSubjects, useTopics } from './useMaterials'

const PANEL = 'subject-panel'
const TABS = [
  { id: 'topics', label: 'Topics' },
  { id: 'notes', label: 'Notes' },
  { id: 'papers', label: 'Past papers' },
  { id: 'articles', label: 'Articles' },
  { id: 'books', label: 'Books' },
  { id: 'lectures', label: 'Lectures' },
]
const TYPE_OF = { notes: 'NOTE', papers: 'PAPER', books: 'BOOK', articles: 'ARTICLE' } as const

function TopicList({ subjectId }: { subjectId: string }) {
  const topics = useTopics(subjectId)
  if (topics.isPending)
    return <div role="status" className="h-32 animate-pulse rounded-lg bg-sage" />
  if (topics.isError) return <Alert tone="error">{materialErrorMessage(topics.error)}</Alert>
  const items = topics.data
  if (items.length === 0) return <p className="text-muted">No topics have been published yet.</p>
  return (
    <div className="space-y-3">
      <p className="text-[15px] text-muted">
        {items.length} {items.length === 1 ? 'topic' : 'topics'}
      </p>
      <ul className="rounded-lg border border-line bg-surface">
        {items.map((topic) => (
          <li key={topic.id} className="border-b border-line last:border-b-0">
            <Link
              to={`/study/search?subject=${subjectId}&topic=${topic.id}`}
              className="flex items-center gap-4 px-5 py-4 hover:bg-sage/40"
            >
              <span className="min-w-0 flex-1">
                <span className="block font-serif text-[22px] leading-[30px] font-medium text-heading">
                  {topic.name}
                </span>
                <span className="block text-[13px] text-muted">
                  {topic.available_content_count > 0
                    ? `${topic.available_content_count} approved items`
                    : 'No approved material yet'}
                </span>
              </span>
              <span aria-hidden="true" className="text-muted">
                ›
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** LIB-02 to LIB-05 for one subject: topics, notes, past papers, books and a link to lectures. */
export function SubjectPage() {
  const { subjectId = '' } = useParams()
  const { params, page, update } = useListParams()
  const tab = TABS.some((t) => t.id === params.get('tab')) ? params.get('tab')! : 'topics'
  const subjects = useSubjects()
  const subject = subjects.data?.find((s) => s.id === subjectId)
  const type = tab in TYPE_OF ? TYPE_OF[tab as keyof typeof TYPE_OF] : undefined
  const list = useMaterialList({ subject_id: subjectId, type, page }, type !== undefined)

  return (
    <AppShell>
      <Breadcrumb
        crumbs={[
          { label: 'Library', to: '/study' },
          { label: 'Subjects', to: '/study' },
          { label: subject?.name ?? 'Subject' },
        ]}
      />
      {subjects.data && !subject ? (
        <Alert tone="error">This subject was not found.</Alert>
      ) : (
        <>
          <PageHeader
            title={subject?.name ?? 'Subject'}
            description="Topics follow the published syllabus. Material appears here only after review."
            action={
              <ButtonLink to={`/practice?subject=${subjectId}`} variant="secondary">
                Practise this subject
              </ButtonLink>
            }
          />
          <Tabs
            label="Subject sections"
            panelId={PANEL}
            tabs={TABS}
            selected={tab}
            onSelect={(id) => update({ tab: id === 'topics' ? '' : id })}
          />
          <div id={PANEL} role="tabpanel" aria-labelledby={`tab-${tab}`} className="space-y-6">
            {tab === 'topics' && <TopicList subjectId={subjectId} />}
            {type && (
              <ResourceList
                state={list}
                page={page}
                onPage={(next) => update({ page: next > 1 ? String(next) : '' })}
                empty="Nothing approved in this section yet."
              />
            )}
            {tab === 'lectures' && (
              <TopicLectures subjectId={subjectId} heading="Lectures for this subject" />
            )}
          </div>
        </>
      )}
    </AppShell>
  )
}
