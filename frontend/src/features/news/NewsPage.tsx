import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'

import { CATEGORIES, CATEGORY_LABELS, getArticles } from '@/api/news'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { Pager } from '@/features/admin/Pager'
import { Tabs } from '@/features/lectures/Tabs'

import { ArticleCard } from './ArticleCard'
import { newsErrorMessage } from './errors'

const PANEL = 'news-list'
const TABS = [
  { id: '', label: 'All' },
  ...CATEGORIES.map((id) => ({ id, label: CATEGORY_LABELS[id] })),
]

/** SCR-06 (news half): reviewed items only, each with its source and date. */
export function NewsPage() {
  const [params, setParams] = useSearchParams()
  const category = CATEGORIES.find((c) => c === params.get('category')) ?? ''
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)
  const list = useQuery({
    queryKey: ['news', category, page],
    queryFn: ({ signal }) => getArticles({ category, page }, signal),
    placeholderData: keepPreviousData,
  })

  function change(next: Record<string, string>) {
    setParams((current) => {
      const merged = new URLSearchParams(current)
      for (const [name, value] of Object.entries(next)) {
        if (value) merged.set(name, value)
        else merged.delete(name)
      }
      return merged
    })
  }

  return (
    <AppShell>
      <PageHeader
        overline="Current affairs"
        title="Reviewed current affairs"
        description="Short items linked to the syllabus. Every item is checked by a reviewer and shows its source and date."
      />
      <Tabs
        label="Categories"
        tabs={TABS}
        selected={category}
        onSelect={(id) => change({ category: id, page: '' })}
        panelId={PANEL}
      />
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div id={PANEL} role="tabpanel" aria-label="Current affairs" className="space-y-4">
          {list.isPending && <p role="status">Loading…</p>}
          {list.isError && (
            <div className="space-y-2">
              <Alert tone="error">{newsErrorMessage(list.error)}</Alert>
              <Button variant="secondary" onClick={() => void list.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {list.data && list.data.items.length === 0 && (
            <div className="panel">
              <p className="text-muted">
                {category
                  ? 'No reviewed items in this category yet.'
                  : 'No reviewed news has been published yet.'}
              </p>
              <Link className="line-link mt-3" to="/study">
                Browse current affairs study materials
              </Link>
            </div>
          )}
          {list.data?.items.map((article) => (
            <ArticleCard key={article.id} article={article} />
          ))}
          {list.data && list.data.total > list.data.page_size && (
            <Pager
              page={page}
              pageSize={list.data.page_size}
              total={list.data.total}
              onPage={(next) => change({ page: String(next) })}
            />
          )}
        </div>
        <aside aria-label="About this page">
          <Card className="space-y-2 border-l-4 !border-l-info">
            <p className="font-medium text-ink">How items get here</p>
            <p className="text-[15px] text-muted">
              Staff add or import each item, write or check a short summary and choose its category.
              Only the headline, a short excerpt, the date and a link to the source are kept.
              Nothing is copied in full, and a match with the syllabus does not mean the story is
              accurate.
            </p>
          </Card>
        </aside>
      </div>
    </AppShell>
  )
}
