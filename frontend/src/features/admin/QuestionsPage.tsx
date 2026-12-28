import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { CONTENT_STATUSES, QUESTION_TYPES, listQuestions } from '@/api/admin'
import { ButtonLink } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'

import { choices, label } from './format'
import { LoadError } from './LoadError'
import { Pager } from './Pager'
import { PickOne } from './pickers'
import { StatusBadge } from './StatusBadge'
import { useListParams } from './useListParams'
import { useAllTopicNames } from './useNames'

export function QuestionsPage() {
  const { get, page, setFilter } = useListParams()
  const filters = { status: get('status'), type: get('type'), topic_id: get('topic_id'), page }
  const list = useQuery({
    queryKey: ['admin', 'questions', filters],
    queryFn: ({ signal }) => listQuestions(filters, signal),
    placeholderData: keepPreviousData,
  })
  const topics = useAllTopicNames()

  return (
    <>
      <PageHeader
        overline="Assessments"
        title="Questions"
        action={
          <div className="flex gap-2">
            <ButtonLink to="/admin/questions/generate" variant="secondary">
              Draft from template
            </ButtonLink>
            <ButtonLink to="/admin/questions/new">New question</ButtonLink>
          </div>
        }
      />
      <div className="grid gap-3 sm:grid-cols-3">
        <SelectField
          label="Status"
          value={filters.status}
          options={choices(CONTENT_STATUSES, 'All statuses')}
          onChange={(e) => setFilter('status', e.target.value)}
        />
        <SelectField
          label="Type"
          value={filters.type}
          options={choices(QUESTION_TYPES, 'All types')}
          onChange={(e) => setFilter('type', e.target.value)}
        />
        <PickOne
          label="Topic"
          list={topics}
          value={filters.topic_id}
          placeholder="All topics"
          unknown="Topic not in this list"
          onChange={(value) => setFilter('topic_id', value)}
        />
      </div>
      {list.isPending && <p role="status">Loading…</p>}
      {list.isError && <LoadError error={list.error} onRetry={() => list.refetch()} />}
      {list.isPlaceholderData && (
        <div role="status" className="animate-pulse rounded-lg bg-sage p-5">
          Refreshing results…
        </div>
      )}
      {list.data && !list.isPlaceholderData && (
        <>
          {list.data.items.length === 0 && <p className="text-sm text-muted">No questions.</p>}
          <ul className="space-y-3">
            {list.data.items.map((item) => (
              <li key={item.id} className="rounded-lg border border-line bg-surface p-4">
                <Link
                  to={`/admin/questions/${item.id}`}
                  className="font-medium text-action underline underline-offset-2"
                >
                  {item.prompt_preview}
                </Link>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-muted">
                  <StatusBadge status={item.status} />
                  {label(item.type)} · Version {item.version}
                  {item.past_paper &&
                    ` · Past paper ${item.past_paper.year}${item.past_paper.question_no ? `, Q${item.past_paper.question_no}` : ''}`}
                </p>
              </li>
            ))}
          </ul>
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
