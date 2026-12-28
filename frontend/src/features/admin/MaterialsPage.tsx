import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { CONTENT_STATUSES, RESOURCE_TYPES, listMaterials, type MaterialCard } from '@/api/admin'
import { Alert } from '@/components/ui/Alert'
import { ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'

import { adminErrorMessage } from './errors'
import { choices, label } from './format'
import { LoadError } from './LoadError'
import { Pager } from './Pager'
import { ReviewActions } from './ReviewActions'
import { StatusBadge } from './StatusBadge'
import { useListParams } from './useListParams'
import { useReview } from './useReview'

export function MaterialsPage() {
  const { get, page, setFilter } = useListParams()
  const filters = { q: get('q'), status: get('status'), type: get('type'), page }
  const list = useQuery({
    queryKey: ['admin', 'materials', filters],
    queryFn: ({ signal }) => listMaterials(filters, signal),
    placeholderData: keepPreviousData,
  })
  const review = useReview('resource')

  const row = (item: MaterialCard) => (
    <Card key={item.id} className="space-y-3 !p-4">
      <div>
        <h2 className="text-xl">{item.title}</h2>
        <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
          <StatusBadge status={item.status} />
          <span>{label(item.type)}</span>
          {item.year ? <span>{item.year}</span> : null}
          {item.has_file ? <span>PDF attached</span> : null}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {(item.status === 'DRAFT' || item.status === 'REJECTED') && (
          <Link
            to={`/admin/materials/${item.id}/edit`}
            aria-label={`Edit: ${item.title}`}
            className="text-sm font-medium text-action underline underline-offset-2"
          >
            Edit
          </Link>
        )}
        {item.status === 'PUBLISHED' && (
          <Link
            to={'/admin/materials/' + item.id + '/edit'}
            aria-label={'View: ' + item.title}
            className="text-sm font-medium text-action underline underline-offset-2"
          >
            View
          </Link>
        )}
        <ReviewActions
          // A new revision starts the actions afresh.
          key={item.revision}
          status={item.status}
          name={item.title}
          busy={review.isPending}
          onDecide={(decision, reason) =>
            review.mutate({ id: item.id, revision: item.revision, decision, reason })
          }
        />
      </div>
    </Card>
  )

  return (
    <>
      <PageHeader
        overline="Academic content"
        title="Materials"
        action={<ButtonLink to="/admin/materials/new">New material</ButtonLink>}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium">
          Search materials
          <input
            type="search"
            className="mt-2 block w-full rounded-lg border border-line bg-surface px-3"
            maxLength={100}
            value={filters.q}
            onChange={(e) => setFilter('q', e.target.value)}
          />
        </label>
        <SelectField
          label="Status"
          value={filters.status}
          options={choices(CONTENT_STATUSES, 'All statuses')}
          onChange={(e) => setFilter('status', e.target.value)}
        />
        <SelectField
          label="Type"
          value={filters.type}
          options={choices(RESOURCE_TYPES, 'All types')}
          onChange={(e) => setFilter('type', e.target.value)}
        />
      </div>
      {review.isError && <Alert tone="error">{adminErrorMessage(review.error)}</Alert>}
      {list.isPending && <p role="status">Loading…</p>}
      {list.isError && <LoadError error={list.error} onRetry={() => list.refetch()} />}
      {list.isPlaceholderData && (
        <div role="status" className="animate-pulse rounded-lg bg-sage p-5">
          Refreshing results…
        </div>
      )}
      {list.data && !list.isPlaceholderData && (
        <>
          {list.data.items.length === 0 && <p className="text-sm text-muted">No materials.</p>}
          <div className="space-y-3">{list.data.items.map(row)}</div>
          <Pager
            page={page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={(next) => setFilter('page', String(next))}
          />
        </>
      )}
    </>
  )
}
