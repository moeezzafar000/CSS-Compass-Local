import { Link } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { Tabs } from '@/features/lectures/Tabs'

import { subjectNameMap } from './format'
import { ResourceList } from './ResourceList'
import { useListParams } from './useListParams'
import { useMaterialList, useSubjects, useTopics } from './useMaterials'

const PANEL = 'books-panel'

/** LIB-05: book references, one tab per subject. We list books and notes on them; no copies. */
export function BooksPage() {
  const { params, page, update } = useListParams()
  const subject = params.get('subject') ?? ''
  // FR-062: books are found by subject and by topic. A topic belongs to one subject.
  const topic = subject ? (params.get('topic') ?? '') : ''
  const subjects = useSubjects()
  const topics = useTopics(subject)
  const list = useMaterialList({
    type: 'BOOK',
    q: params.get('q') || undefined,
    subject_id: subject || undefined,
    topic_id: topic || undefined,
    page,
  })

  return (
    <AppShell>
      <Breadcrumb
        crumbs={[
          { label: 'Library', to: '/study' },
          { label: 'Books and references', to: '/study/books' },
          { label: 'All subjects' },
        ]}
      />
      <PageHeader
        title="Books and references"
        description="Search by title or author. Open a book to find a library copy, visit the publisher or read an open textbook."
      />
      <Link
        className="text-sm font-medium underline underline-offset-4"
        to="/study/syllabus?paper=alternative"
      >
        Comparative Study of Major Religions · Papers and books
      </Link>
      <form
        role="search"
        className="flex max-w-xl gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          update({ q: String(new FormData(event.currentTarget).get('query') ?? '').trim() })
        }}
      >
        <input
          key={params.get('q') ?? ''}
          type="search"
          name="query"
          aria-label="Book title or author"
          maxLength={100}
          className="min-w-0 grow rounded-md border border-line bg-surface px-3 py-2"
          defaultValue={params.get('q') ?? ''}
          placeholder="Book title or author"
        />
        <button type="submit" className="rounded-md bg-action px-4 py-2 text-white">
          Search
        </button>
        {params.get('q') && (
          <button type="button" className="text-action underline" onClick={() => update({ q: '' })}>
            Clear
          </button>
        )}
      </form>
      <Tabs
        label="Subjects"
        panelId={PANEL}
        selected={subject}
        onSelect={(id) => update({ subject: id, topic: '' })}
        tabs={[
          { id: '', label: 'All' },
          ...(subjects.data ?? []).map((s) => ({ id: s.id, label: s.name })),
        ]}
      />
      {subject && topics.data && topics.data.length > 0 && (
        <div className="max-w-sm">
          <SelectField
            label="Topic"
            value={topic}
            onChange={(e) => update({ topic: e.target.value })}
            options={[
              { value: '', label: 'All topics' },
              ...topics.data.map((t) => ({ value: t.id, label: t.name })),
            ]}
          />
        </div>
      )}
      <div id={PANEL} role="tabpanel" aria-labelledby={`tab-${subject || 'all'}`}>
        <ResourceList
          state={list}
          page={page}
          onPage={(next) => update({ page: next > 1 ? String(next) : '' })}
          empty="No books match these filters. Try another subject or clear the search."
          subjectNames={subjectNameMap(subjects.data)}
        />
      </div>
    </AppShell>
  )
}
