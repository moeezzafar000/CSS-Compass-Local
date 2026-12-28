import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { PageHeader } from '@/components/ui/PageHeader'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { Tabs } from '@/features/lectures/Tabs'
import { TopicLectures } from '@/features/lectures/TopicLectures'
import type { ResourceType } from '@/api/materials'

import { subjectNameMap } from './format'
import { ResourceList } from './ResourceList'
import { SearchBox } from './SearchBox'
import { useListParams } from './useListParams'
import { useMaterialList, useSubjects, useTopics } from './useMaterials'

const PANEL = 'search-panel'
const TYPES: { id: string; label: string }[] = [
  { id: '', label: 'All' },
  { id: 'NOTE', label: 'Notes' },
  { id: 'ARTICLE', label: 'Articles' },
  { id: 'PAPER', label: 'Past papers' },
  { id: 'BOOK', label: 'Books' },
  { id: 'VIDEO', label: 'Lectures' },
]

/** LIB-07: search published material by words, with the subject, topic and type filters. */
export function SearchPage() {
  const { params, page, update } = useListParams()
  const q = params.get('q') ?? ''
  const subject = params.get('subject') ?? ''
  const topic = params.get('topic') ?? ''
  const type = TYPES.some((t) => t.id === params.get('type')) ? (params.get('type') ?? '') : ''
  const subjects = useSubjects()
  const topics = useTopics(subject)
  const topicName = topics.data?.find((t) => t.id === topic)?.name
  const hasQuery = type !== '' || q !== '' || subject !== '' || topic !== ''
  const list = useMaterialList(
    {
      q: q || undefined,
      subject_id: subject || undefined,
      topic_id: topic || undefined,
      type: (type || undefined) as ResourceType | undefined,
      page,
    },
    hasQuery,
  )

  return (
    <AppShell>
      <Breadcrumb crumbs={[{ label: 'Library', to: '/study' }, { label: topicName ?? 'Search' }]} />
      <PageHeader overline="Library" title="Search the library" />
      <SearchBox key={q} initial={q} onSearch={(text) => update({ q: text })} />
      {topicName && <p className="text-[15px] text-muted">Topic: {topicName}</p>}
      {topic && type !== 'VIDEO' && <TopicLectures topicId={topic} />}
      <Tabs
        label="Result types"
        panelId={PANEL}
        selected={type}
        onSelect={(id) => update({ type: id })}
        tabs={TYPES}
      />
      <div
        id={PANEL}
        role="tabpanel"
        aria-labelledby={`tab-${type || 'all'}`}
        className="space-y-4"
      >
        {!hasQuery ? (
          <Alert tone="info">Type a word or a topic above to search approved material.</Alert>
        ) : (
          <>
            {list.data && (
              <p className="text-[15px] text-muted">
                {list.data.total} {list.data.total === 1 ? 'result' : 'results'} from approved
                material only
              </p>
            )}
            <ResourceList
              state={list}
              page={page}
              onPage={(next) => update({ page: next > 1 ? String(next) : '' })}
              empty="Nothing matches. Try fewer or different words."
              subjectNames={subjectNameMap(subjects.data)}
            />
          </>
        )}
      </div>
    </AppShell>
  )
}
