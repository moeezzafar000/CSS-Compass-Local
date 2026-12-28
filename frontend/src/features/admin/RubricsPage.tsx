import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { CONTENT_STATUSES, RUBRIC_TYPES, listRubrics } from '@/api/admin'
import { getSubjects } from '@/api/materials'
import { ButtonLink } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'

import { choices, label } from './format'
import { LoadError } from './LoadError'
import { Pager } from './Pager'
import { StatusBadge } from './StatusBadge'
import { useListParams } from './useListParams'

export function RubricsPage() {
  const { get, page, setFilter } = useListParams()
  const filters = { status: get('status'), type: get('type'), subject_id: get('subject_id'), page }
  const list = useQuery({
    queryKey: ['admin', 'rubrics', filters],
    queryFn: ({ signal }) => listRubrics(filters, signal),
    placeholderData: keepPreviousData,
  })
  const subjects = useQuery({
    queryKey: ['subjects'],
    queryFn: ({ signal }) => getSubjects(signal),
  })

  return (
    <>
      <PageHeader
        overline="Assessments"
        title="Rubrics"
        action={<ButtonLink to="/admin/rubrics/new">New rubric</ButtonLink>}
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
          options={choices(RUBRIC_TYPES, 'All types')}
          onChange={(e) => setFilter('type', e.target.value)}
        />
        <SelectField
          label="Subject"
          value={filters.subject_id}
          options={[
            { value: '', label: 'All subjects' },
            ...(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name })),
          ]}
          onChange={(e) => setFilter('subject_id', e.target.value)}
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
          {list.data.items.length === 0 && <p className="text-sm text-muted">No rubrics.</p>}
          <ul className="space-y-3">
            {list.data.items.map((item) => (
              <li key={item.id} className="rounded-lg border border-line bg-surface p-4">
                <Link
                  to={`/admin/rubrics/${item.id}`}
                  className="font-medium text-action underline underline-offset-2"
                >
                  {item.title}
                </Link>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-muted">
                  <StatusBadge status={item.status} />
                  {label(item.question_type)} · Version {item.version} · {item.concept_count}{' '}
                  concepts · {item.criterion_count} criteria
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
