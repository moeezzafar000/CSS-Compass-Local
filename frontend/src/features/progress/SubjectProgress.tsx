import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { getSubjectProgress, type SubjectProgressRow } from '@/api/subjectProgress'
import { Card } from '@/components/ui/Card'

import { Failed } from './LoadStates'

/** "4 of 12 questions attempted". An empty catalogue is said plainly, never shown as 0 %. */
function countText(done: number, available: number, noun: string, verb: string): string {
  if (available === 0) return `No approved ${noun} yet`
  return `${done} of ${available} ${noun} ${verb}`
}

function Row({ row }: { row: SubjectProgressRow }) {
  return (
    <li className="space-y-1 border-t border-line py-3">
      <Link
        to={`/study/subjects/${row.subject_id}`}
        className="font-medium text-heading underline underline-offset-2"
      >
        {row.subject_name}
      </Link>
      <p className="text-[15px]">
        {countText(row.questions_attempted, row.questions_available, 'questions', 'attempted')}
      </p>
      {row.questions_available > 0 && (
        <div className="h-1.5 rounded-full bg-sage">
          <div
            className="h-full rounded-full bg-action"
            style={{
              width: Math.min(100, (row.questions_attempted / row.questions_available) * 100) + '%',
            }}
          />
        </div>
      )}
      <p className="text-[15px]">
        {countText(row.resources_opened, row.resources_available, 'resources', 'opened')}
      </p>
    </li>
  )
}

/** FR-004: two counts per compulsory subject. Opening a resource is not mastery. */
export function SubjectProgress() {
  const query = useQuery({
    queryKey: ['me', 'subject-progress'],
    queryFn: ({ signal }) => getSubjectProgress(signal),
  })
  return (
    <Card className="space-y-2" aria-labelledby="subject-progress-title">
      <h2 id="subject-progress-title">By subject</h2>
      {query.isPending && (
        <div role="status">
          <span className="sr-only">Loading…</span>
          <div className="h-24 animate-pulse rounded-lg bg-sage" />
        </div>
      )}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {query.isSuccess && query.data.length === 0 && (
        <p className="text-muted">No compulsory subjects are published yet.</p>
      )}
      {query.isSuccess && query.data.length > 0 && (
        <>
          <ul className="grid gap-x-6 gap-y-2 sm:grid-cols-2 xl:grid-cols-3">
            {query.data.map((row) => (
              <Row key={row.subject_id} row={row} />
            ))}
          </ul>
          <p className="text-[13px] text-muted">
            Counts are distinct questions you answered and resources you opened, out of what is
            approved today. Opening a resource does not mean you have mastered it.
          </p>
        </>
      )}
    </Card>
  )
}
