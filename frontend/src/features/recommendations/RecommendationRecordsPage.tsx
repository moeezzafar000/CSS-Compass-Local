import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { getRecommendationRecords } from '@/api/recommendations'
import { AppShell } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { Failed, Loading } from '@/features/progress/LoadStates'

import { when } from './recordText'

/** A1.19: the student's earlier recommendations, newest first. Each opens its stored reasons. */
export function RecommendationRecordsPage() {
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: ['me', 'recommendation-records', page],
    queryFn: ({ signal }) => getRecommendationRecords(page, signal),
  })
  const data = query.data
  const lastPage = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  return (
    <AppShell width="max-w-4xl">
      <PageHeader
        overline="Progress"
        title="Earlier suggestions"
        description="Each time you asked what to study next, the answer and its reasons were saved. Open one to see why it was made, as it was made then."
      />
      {query.isPending && <Loading />}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {data && data.items.length === 0 && (
        <p className="text-muted">
          Nothing is saved yet. Open{' '}
          <Link to="/recommendations" className="underline underline-offset-2">
            What to study next
          </Link>{' '}
          to get your first suggestions.
        </p>
      )}
      {data && data.items.length > 0 && (
        <div className="space-y-3">
          {data.items.map((record) => (
            <Card key={record.id} className="space-y-1">
              <h3>
                <Link
                  to={`/recommendations/records/${record.id}`}
                  className="underline underline-offset-2"
                >
                  {when(record.created_at)}
                </Link>
              </h3>
              <p className="text-[15px]">
                {record.suggestions} {record.suggestions === 1 ? 'suggestion' : 'suggestions'} ·{' '}
                {record.cold_start ? 'syllabus order, no marked practice yet' : record.message}
              </p>
            </Card>
          ))}
          <div className="flex items-center gap-3">
            <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Newer
            </Button>
            <span className="text-[13px] text-muted">
              Page {page} of {lastPage}
            </span>
            <Button
              variant="secondary"
              disabled={page >= lastPage}
              onClick={() => setPage(page + 1)}
            >
              Older
            </Button>
          </div>
        </div>
      )}
    </AppShell>
  )
}
