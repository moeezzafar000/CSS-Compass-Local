import { useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { getAttemptResults } from '@/api/attempts'
import type { PaperLayout } from '@/api/mockPapers'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'

import { practiceErrorMessage } from './errors'
import { indexPaper } from './paper'
import { PaperScore } from './PaperScore'
import { ResultItems } from './ResultItems'

const POLL_MS = 4000

function clock(iso: string | null) {
  return iso
    ? new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
    : null
}

function Step({
  done,
  failed,
  title,
  note,
}: {
  done: boolean
  failed?: boolean
  title: string
  note?: string
}) {
  return (
    <li className="flex flex-wrap gap-3">
      <span aria-hidden="true">{failed ? '✕' : done ? '✓' : '…'}</span>
      <span>
        <span className="block font-medium text-heading">{title}</span>
        {note && <span className="block text-[13px] text-muted">{note}</span>}
      </span>
    </li>
  )
}

/**
 * After submit (API-18): "being marked" is a 200 with status SUBMITTED or EVALUATING and no
 * items, polled until it changes. Marks show only when the server sent them.
 */
export function AttemptOutcome({
  attemptId,
  title,
  paper,
}: {
  attemptId: string
  title: string
  /** T5: a mock paper's layout, to show marks by part and paper numbers. */
  paper?: PaperLayout | null
}) {
  const query = useQuery({
    queryKey: ['attempt', attemptId, 'results'],
    queryFn: ({ signal }) => getAttemptResults(attemptId, signal),
    refetchInterval: (q) =>
      q.state.data && ['SUBMITTED', 'EVALUATING', 'IN_PROGRESS'].includes(q.state.data.status)
        ? POLL_MS
        : false,
  })
  const data = query.data
  const marked = data?.status === 'COMPLETED' || data?.status === 'COMPLETED_PARTIAL'
  const client = useQueryClient()
  useEffect(() => {
    if (marked) void client.invalidateQueries({ queryKey: ['me'] })
  }, [client, marked, attemptId])
  const failed = data?.status === 'EVALUATION_FAILED'

  return (
    <AppShell width="max-w-6xl">
      <PageHeader
        overline={title}
        title={
          marked
            ? 'Your result'
            : failed
              ? 'We could not check this attempt'
              : 'Your answers are being checked'
        }
      />
      {query.isError && <Alert tone="error">{practiceErrorMessage(query.error)}</Alert>}
      {failed && (
        <Alert tone="error">
          The check did not finish. Your answers are saved and nothing was lost. No mark has been
          given yet.
        </Alert>
      )}
      {data && (
        <Card className="space-y-4">
          <ul className="flex flex-wrap gap-4 text-sm">
            <Step done title="Answers saved" />
            <Step done title="Submitted" note={clock(data.submitted_at) ?? undefined} />
            <Step
              done={marked}
              failed={failed}
              title={marked ? 'Checked' : failed ? 'Check failed' : 'Check running'}
              note={marked || failed ? undefined : 'Your work is saved while feedback is prepared.'}
            />
          </ul>
          {marked &&
          data.items.length > 0 &&
          data.items.every((i) => i.mark === null && i.type !== 'MCQ' && i.type !== 'SHORT') ? (
            <p className="text-muted">Writing saved. See the assessment details below.</p>
          ) : (
            marked && (
              <>
                <p className="font-serif text-4xl text-heading">
                  {data.overall_mark === null
                    ? 'No total yet'
                    : `${data.overall_mark} / ${data.max_mark}`}
                </p>
                <p className="text-sm text-muted">
                  {data.items.filter((i) => i.mark !== null).length} of {data.items.length}{' '}
                  questions scored.{' '}
                  {data.items.some((i) => i.mark !== null && !['MCQ', 'SHORT'].includes(i.type)) &&
                    'Written marks are AI practice estimates.'}
                </p>
                {data.status === 'COMPLETED_PARTIAL' && (
                  <p className="text-muted">
                    Some answers could not be marked automatically, so there is no total yet.
                  </p>
                )}
              </>
            )
          )}
          {!marked && !failed && (
            <p className="text-muted">
              {data.message} You can leave this page. Your answers are safe, and the result will
              appear under My attempts when ready.
            </p>
          )}
          <div className="flex flex-wrap gap-3">
            <ButtonLink to="/practice/history" variant="secondary">
              My attempts
            </ButtonLink>
            <ButtonLink to="/practice" variant="secondary">
              Practise again
            </ButtonLink>
          </div>
        </Card>
      )}
      {marked && paper && <PaperScore attemptId={attemptId} />}
      {marked && data && (
        <ResultItems
          attemptId={attemptId}
          items={data.items}
          numbers={paper ? indexPaper(paper).numberOf : undefined}
        />
      )}
    </AppShell>
  )
}
