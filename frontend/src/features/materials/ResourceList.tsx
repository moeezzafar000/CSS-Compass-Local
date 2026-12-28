import { Link, useLocation } from 'react-router'

import type { ResourceCard } from '@/api/materials'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Pager } from '@/features/admin/Pager'

import { BookmarkButton } from './BookmarkButton'
import { materialErrorMessage } from './errors'
import { cardLink, metaLine, TYPE_LABEL } from './format'
import { PAGE_SIZE } from './useMaterials'

interface ListState {
  isPlaceholderData?: boolean
  isPending: boolean
  isError: boolean
  error: unknown
  data?: { items: ResourceCard[]; total: number }
  refetch: () => unknown
}

export function ResourceRow({
  card,
  subjectNames,
  detail,
}: {
  card: ResourceCard
  subjectNames?: Map<string, string>
  detail?: string
}) {
  const loc = useLocation()
  return (
    <li className="flex items-start justify-between gap-4 border-b border-line px-5 py-4 last:border-b-0">
      <div className="min-w-0 space-y-1">
        <p className="eyebrow">
          {TYPE_LABEL[card.type]}
          {card.type === 'PAPER' &&
            (card.source?.url?.includes('fpsc.gov.pk')
              ? ' · FPSC source'
              : ' · Archive · verify copy')}
        </p>
        <h3>
          <Link
            state={{ from: loc.pathname + loc.search }}
            to={cardLink(card)}
            className="hover:underline"
          >
            {card.title}
          </Link>
        </h3>
        <p className="text-[13px] text-muted">
          {detail ?? metaLine(card, subjectNames?.get(card.subject_id))}
        </p>
      </div>
      <BookmarkButton id={card.id} title={card.title} saved={card.bookmarked} />
    </li>
  )
}

/** Loading, error, empty and paged states shared by every material list. */
export function ResourceList({
  state,
  page,
  onPage,
  empty,
  subjectNames,
  footer,
  pageSize = PAGE_SIZE,
}: {
  state: ListState
  page: number
  onPage: (page: number) => void
  empty: string
  subjectNames?: Map<string, string>
  footer?: string
  pageSize?: number
}) {
  if (state.isPlaceholderData)
    return (
      <div role="status" className="animate-pulse rounded-lg bg-sage p-5">
        Refreshing results…
      </div>
    )
  if (state.isPending) {
    return (
      <div role="status">
        <span className="sr-only">Loading…</span>
        <div className="h-48 animate-pulse rounded-lg bg-sage" />
      </div>
    )
  }
  if (state.isError) {
    return (
      <div className="space-y-2">
        <Alert tone="error">{materialErrorMessage(state.error)}</Alert>
        <Button variant="secondary" onClick={() => void state.refetch()}>
          Retry
        </Button>
      </div>
    )
  }
  const items = state.data?.items ?? []
  if (items.length === 0) return <p className="text-muted">{empty}</p>
  const total = state.data?.total ?? items.length
  return (
    <div className="space-y-4">
      <ul className="rounded-lg border border-line bg-surface">
        {items.map((card) => (
          <ResourceRow key={card.id} card={card} subjectNames={subjectNames} />
        ))}
      </ul>
      <p className="text-[13px] text-muted">
        Showing {items.length} of {total}. {footer}
      </p>
      {total > pageSize && <Pager page={page} pageSize={pageSize} total={total} onPage={onPage} />}
    </div>
  )
}
