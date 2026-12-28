import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { getFeedSource, getJob, queueImport } from '@/api/news'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { dateTime } from '@/features/news/format'

import { adminErrorMessage } from './errors'

/** API-33 and API-34: start an import and watch it finish. Hidden detail: no feed, no button. */
export function ImportPanel() {
  const queryClient = useQueryClient()
  const source = useQuery({
    queryKey: ['admin', 'news-source'],
    queryFn: ({ signal }) => getFeedSource(signal),
  })
  const start = useMutation({
    mutationFn: queueImport,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'news-source'] }),
  })
  const jobId = start.data?.job_id ?? source.data?.last_job_id ?? null
  const job = useQuery({
    queryKey: ['admin', 'job', jobId],
    queryFn: ({ signal }) => getJob(jobId!, signal),
    enabled: jobId !== null && source.data?.configured === true,
    refetchInterval: (query) =>
      query.state.data?.state === 'QUEUED' || query.state.data?.state === 'RUNNING' ? 1500 : false,
  })
  const running = job.data?.state === 'QUEUED' || job.data?.state === 'RUNNING'

  // When a run ends, reload the list and the source (last success time) once.
  const endedJob = job.data && !running ? job.data.id : null
  useEffect(() => {
    if (endedJob) void queryClient.invalidateQueries({ queryKey: ['admin', 'news'] })
  }, [endedJob, queryClient])

  if (!source.data) return null
  if (!source.data.configured) {
    return (
      <Alert tone="info">
        <strong>Automatic import is turned off.</strong> Items are added by staff until a feed is
        approved. Write a short summary; do not copy articles.
      </Alert>
    )
  }
  const last = job.data
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          disabled={start.isPending || running}
          onClick={() => start.mutate()}
        >
          {running ? 'Importing…' : `Import from ${source.data.name ?? 'the feed'}`}
        </Button>
        <span className="text-[13px] text-muted">
          {source.data.last_success_at
            ? `Last successful import: ${dateTime(source.data.last_success_at)}`
            : 'No successful import yet.'}
        </span>
      </div>
      {start.isError && <Alert tone="error">{adminErrorMessage(start.error)}</Alert>}
      {last?.state === 'FAILED' && (
        <Alert tone="error">
          The last import failed: {last.last_error}. Published items are unchanged. You can add
          items by hand.
        </Alert>
      )}
      {last?.state === 'DONE' && (
        <Alert tone="success">
          Import finished: {last.kept} new, {last.duplicates} already stored, {last.rejected}{' '}
          rejected, {last.held} held for a category.
        </Alert>
      )}
    </div>
  )
}
