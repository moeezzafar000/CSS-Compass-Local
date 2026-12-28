import { useState } from 'react'

import type { ResourceType } from '@/api/materials'
import { AppShell } from '@/components/layout/AppShell'
import { PageHeader } from '@/components/ui/PageHeader'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { Tabs } from '@/features/lectures/Tabs'

import { subjectNameMap } from './format'
import { ResourceList } from './ResourceList'
import { useBookmarkList, useSubjects } from './useMaterials'

const PANEL = 'bookmarks-panel'
const GROUPS: { id: string; label: string; types: ResourceType[] | null }[] = [
  { id: 'all', label: 'All', types: null },
  { id: 'notes', label: 'Notes', types: ['NOTE', 'MODEL_ANSWER', 'ARTICLE'] },
  { id: 'papers', label: 'Past papers', types: ['PAPER'] },
  { id: 'books', label: 'Books', types: ['BOOK'] },
  { id: 'lectures', label: 'Lectures', types: ['VIDEO'] },
]
const PAGE = 50

/** LIB-08: the student's own saved items. Withdrawn items are left out by the server. */
export function BookmarksPage() {
  const [page, setPage] = useState(1)
  const [group, setGroup] = useState('all')
  const subjects = useSubjects()
  const bookmarks = useBookmarkList(page, PAGE)
  const items = bookmarks.data?.items ?? []
  const types = GROUPS.find((g) => g.id === group)?.types ?? null
  const shown = types ? items.filter((card) => types.includes(card.type)) : items
  // Counts are exact only when everything fits on one page.
  const single = (bookmarks.data?.total ?? 0) <= PAGE
  const label = (g: (typeof GROUPS)[number]) => {
    if (!bookmarks.data || !single) return g.label
    const n = g.types ? items.filter((card) => g.types!.includes(card.type)).length : items.length
    return `${g.label} (${n})`
  }

  return (
    <AppShell>
      <Breadcrumb crumbs={[{ label: 'Library', to: '/study' }, { label: 'Bookmarks' }]} />
      <PageHeader
        title="Bookmarks"
        description="Items you saved to come back to. Only you can see them."
      />
      <Tabs
        label="Saved item types"
        panelId={PANEL}
        selected={group}
        onSelect={setGroup}
        tabs={GROUPS.map((g) => ({ id: g.id, label: label(g) }))}
      />
      <div id={PANEL} role="tabpanel" aria-labelledby={`tab-${group}`}>
        <ResourceList
          state={{
            ...bookmarks,
            data: bookmarks.data && { items: shown, total: bookmarks.data.total },
          }}
          page={page}
          onPage={setPage}
          pageSize={PAGE}
          empty="Nothing saved here yet. Use Save on any item in the library."
          subjectNames={subjectNameMap(subjects.data)}
        />
      </div>
    </AppShell>
  )
}
