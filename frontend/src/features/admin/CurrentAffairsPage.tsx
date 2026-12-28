import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { CONTENT_STATUSES, type ContentStatus } from '@/api/admin'
import {
  CATEGORIES,
  CATEGORY_LABELS,
  createArticle,
  listAdminArticles,
  updateArticle,
  type AdminArticle,
  type Category,
} from '@/api/news'
import { Alert } from '@/components/ui/Alert'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { shortDate } from '@/features/news/format'

import { ArticleForm } from './ArticleForm'
import { adminErrorMessage, adminFieldErrors } from './errors'
import { choices } from './format'
import { ImportPanel } from './ImportPanel'
import { LoadError } from './LoadError'
import { Pager } from './Pager'
import { ReviewActions } from './ReviewActions'
import { StatusBadge } from './StatusBadge'
import { useListParams } from './useListParams'
import { useReview } from './useReview'

const FLAGS = {
  WEAK: 'Held: weak match with the syllabus. Choose a category.',
  AMBIGUOUS: 'Held: two categories matched equally. Choose one.',
  DUPLICATE_TITLE: 'Held: the same headline is already stored.',
  LOW_CONFIDENCE: 'Held: the model is not sure enough. Choose a category.',
  NOT_RELEVANT:
    'Held: the model thinks this is not CSS current affairs. Reject it, or choose a category to keep it.',
} as const

const STATUS_WORDS: Record<ContentStatus, string> = {
  DRAFT: 'draft',
  PENDING_REVIEW: 'waiting for review',
  PUBLISHED: 'published',
  REJECTED: 'rejected',
  WITHDRAWN: 'withdrawn',
}

function Row({
  item,
  busy,
  onDecide,
  onCategory,
}: {
  item: AdminArticle
  busy: boolean
  onDecide: (
    decision: Parameters<Parameters<typeof ReviewActions>[0]['onDecide']>[0],
    reason?: string,
  ) => void
  onCategory: (category: Category) => void
}) {
  const editable = item.status === 'DRAFT' || item.status === 'REJECTED'
  return (
    <Card className="space-y-3 !p-4">
      <div>
        <h2 className="text-xl">{item.title}</h2>
        <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
          <StatusBadge status={item.status} />
          <span>
            {item.source_name} · {shortDate(item.published_at)}
          </span>
          <Badge>{item.origin === 'RSS' ? 'Imported' : 'Added by hand'}</Badge>
          {item.categories.length > 0 && (
            <span>{item.categories.map((c) => CATEGORY_LABELS[c]).join(', ')}</span>
          )}
        </p>
        <p className="mt-1 text-[15px] text-ink">{item.summary ?? item.permitted_excerpt}</p>
        {item.matched_terms.length > 0 && item.origin === 'RSS' && (
          <p className="text-[13px] text-muted">
            Matched words: {item.matched_terms.join(', ')} (score {item.score.toFixed(2)})
          </p>
        )}
        {item.classifier && (
          <p className="text-[13px] text-muted">
            Model’s best guess:{' '}
            {item.classifier.label === 'NOT_RELEVANT'
              ? 'not relevant'
              : CATEGORY_LABELS[item.classifier.label]}{' '}
            ({Math.floor(item.classifier.confidence * 100)}% confident)
          </p>
        )}
      </div>
      {item.review_flag && !(item.review_flag === 'DUPLICATE_TITLE' && item.same_title_as) && (
        <Alert tone="warning">{FLAGS[item.review_flag]}</Alert>
      )}
      {item.same_title_as && (
        <Alert tone="warning">
          Same headline as “{item.same_title_as.title}” from {item.same_title_as.source_name} (
          {STATUS_WORDS[item.same_title_as.status]}). Both are kept as separate items. Check this is
          not a repeat before publishing.
        </Alert>
      )}
      <div className="flex flex-wrap items-end gap-3">
        {editable && (
          <SelectField
            label="Category"
            value={item.categories[0] ?? ''}
            disabled={busy}
            options={[
              { value: '', label: 'Not chosen' },
              ...CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABELS[c] })),
            ]}
            onChange={(e) => e.target.value && onCategory(e.target.value as Category)}
          />
        )}
        <ReviewActions
          key={item.revision}
          status={item.status}
          name={item.title}
          busy={busy}
          onDecide={onDecide}
        />
      </div>
    </Card>
  )
}

/** M07 admin: import or add items, fix categories, then review them (API-32). */
export function CurrentAffairsPage() {
  const { get, page, setFilter } = useListParams()
  const filters = { status: get('status'), category: get('category'), page }
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const list = useQuery({
    queryKey: ['admin', 'news', filters],
    queryFn: ({ signal }) => listAdminArticles(filters, signal),
    placeholderData: keepPreviousData,
  })
  const review = useReview('article')
  const create = useMutation({
    mutationFn: createArticle,
    onSuccess: () => {
      setAdding(false)
      return queryClient.invalidateQueries({ queryKey: ['admin', 'news'] })
    },
  })
  const recategorise = useMutation({
    mutationFn: ({ item, category }: { item: AdminArticle; category: Category }) =>
      updateArticle(item.id, { expected_revision: item.revision, categories: [category] }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['admin', 'news'] }),
  })
  const failure = review.error ?? recategorise.error

  return (
    <>
      <PageHeader
        overline="Academic content"
        title="Current affairs"
        action={<Button onClick={() => setAdding(true)}>New item</Button>}
      />
      <ImportPanel />
      {adding && (
        <ArticleForm
          busy={create.isPending}
          errors={adminFieldErrors(create.error)}
          onSubmit={(body) => create.mutate(body)}
          onCancel={() => setAdding(false)}
        />
      )}
      {create.isError && <Alert tone="error">{adminErrorMessage(create.error)}</Alert>}
      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          label="Status"
          value={filters.status}
          options={choices(CONTENT_STATUSES as readonly ContentStatus[], 'All statuses')}
          onChange={(e) => setFilter('status', e.target.value)}
        />
        <SelectField
          label="Category"
          value={filters.category}
          options={[
            { value: '', label: 'All categories' },
            ...CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABELS[c] })),
          ]}
          onChange={(e) => setFilter('category', e.target.value)}
        />
      </div>
      {failure && <Alert tone="error">{adminErrorMessage(failure)}</Alert>}
      {list.isPending && <p role="status">Loading…</p>}
      {list.isError && <LoadError error={list.error} onRetry={() => list.refetch()} />}
      {list.data && (
        <>
          {list.data.items.length === 0 && <p className="text-sm text-muted">No items.</p>}
          <div className="space-y-3">
            {list.data.items.map((item) => (
              <Row
                key={item.id}
                item={item}
                busy={review.isPending || recategorise.isPending}
                onDecide={(decision, reason) =>
                  review.mutate({ id: item.id, revision: item.revision, decision, reason })
                }
                onCategory={(category) => recategorise.mutate({ item, category })}
              />
            ))}
          </div>
          <Pager
            page={page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={(next) => setFilter('page', String(next))}
          />
        </>
      )}
      <p className="text-[13px] text-muted">
        Every item needs a source, a date and a category before review. Only a headline, a short
        excerpt, a link and the date are stored.
      </p>
    </>
  )
}
