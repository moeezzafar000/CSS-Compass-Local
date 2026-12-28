import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  askReviewer,
  personalReviews,
  reviewQueue,
  updateReview,
  type Review,
} from '@/api/answerReviews'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useAuth } from '@/features/auth/useAuth'

const states = {
  WAITING: 'Waiting for a reviewer',
  ASSIGNED: 'Reviewer assigned',
  RELEASED: 'Feedback released',
}
const input = 'mt-1 block w-full rounded-md border border-line bg-surface p-3 text-ink'
function History({ review: r, staff = false }: { review: Review; staff?: boolean }) {
  return (
    <div className="space-y-3">
      <p className="font-semibold text-heading" role="status">
        {states[r.state]}
      </p>
      {staff && (
        <p className="text-sm text-muted">
          Question version {r.version} ·{' '}
          {r.rubric_version ? 'Rubric v' + r.rubric_version : 'Review checklist'}
        </p>
      )}
      <ol className="space-y-3">
        {r.history?.map((h, i) => (
          <li key={i} className="border-l-2 border-line pl-3 text-sm wrap-anywhere">
            <p className="text-muted">
              {h.action} · {new Date(h.at).toLocaleString()}
            </p>
            {h.criterion && (
              <div className="space-y-2 py-2 whitespace-pre-wrap">
                <strong>{h.criterion}</strong>
                <blockquote className="font-serif text-lg">“{h.quote}”</blockquote>
                <p>{h.feedback}</p>
                <p>
                  <strong>Next step</strong> · {h.next_step}
                </p>
              </div>
            )}
            {h.reason && <p>{h.reason}</p>}
            {h.revision_text && (
              <details>
                <summary>Revised answer</summary>
                <p className="whitespace-pre-wrap">{h.revision_text}</p>
              </details>
            )}
          </li>
        ))}
      </ol>
    </div>
  )
}

function fields(form: HTMLFormElement) {
  return Object.fromEntries(Array.from(new FormData(form), ([k, v]) => [k, String(v)]))
}
function TextBox({
  name,
  label,
  optional = false,
}: {
  name: string
  label: string
  optional?: boolean
}) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <textarea
        required={!optional}
        name={name}
        maxLength={optional ? 20000 : 2000}
        className={input}
        rows={optional ? 5 : 2}
      />
    </label>
  )
}

export function RequestReview({ attempt, question }: { attempt: string; question: string }) {
  const key = ['answerReviews', attempt]
  const client = useQueryClient()
  const query = useQuery({
    queryKey: key,
    queryFn: () => personalReviews(attempt),
    refetchInterval: (q) => (q.state.data?.some((r) => r.state !== 'RELEASED') ? 15000 : false),
  })
  const r = query.data?.find((x) => x.question_id === question)
  const change = useMutation({
    mutationFn: (data: Record<string, string>) =>
      r ? updateReview(r, 'appeal', data) : askReviewer(attempt, question),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  })
  if (query.isError)
    return (
      <Alert tone="warning">
        Could not load reviews. <button onClick={() => query.refetch()}>Retry</button>
      </Alert>
    )
  if (!query.data) return <p>Checking review status…</p>
  return (
    <section className="space-y-3 rounded-lg bg-sage p-4">
      <p className="eyebrow">Human feedback</p>
      {r ? (
        <History review={r} />
      ) : (
        <>
          <p className="text-sm">
            Share this answer with an assigned reviewer for written advice. Your marks stay
            unchanged.
          </p>
          <Button disabled={change.isPending} onClick={() => change.mutate({})}>
            Request review
          </Button>
        </>
      )}
      {r?.state === 'RELEASED' && (
        <details>
          <summary className="cursor-pointer font-medium">Appeal or submit a revision</summary>
          <form
            className="mt-3 space-y-3"
            onSubmit={(e) => {
              e.preventDefault()
              change.mutate(fields(e.currentTarget))
            }}
          >
            <TextBox name="reason" label="What should the reviewer reconsider?" />
            <TextBox name="revision_text" label="Revised answer (optional)" optional />
            <Button disabled={change.isPending}>Request another review</Button>
          </form>
        </details>
      )}
      {change.isError && <Alert tone="error">{change.error.message}</Alert>}
    </section>
  )
}

function QueueItem({ r }: { r: Review }) {
  const client = useQueryClient()
  const mutate = useMutation({
    mutationFn: (data: Record<string, string>) =>
      updateReview(r, r.state === 'WAITING' ? 'claim' : 'release', data),
    onSettled: () => client.invalidateQueries({ queryKey: ['answerQueue'] }),
  })
  return (
    <Card className="space-y-4 wrap-anywhere">
      <p className="eyebrow">
        {r.kind} · {new Date(r.created_at).toLocaleString()}
      </p>
      {r.state === 'WAITING' ? (
        <Button onClick={() => mutate.mutate({})} disabled={mutate.isPending}>
          Assign to me
        </Button>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-4">
            <p className="font-serif text-xl text-heading">{r.prompt}</p>
            <blockquote className="rounded-md bg-sage p-4 whitespace-pre-wrap">
              {r.answer}
            </blockquote>
            {r.accepted?.length ? <p>Key at submission · {r.accepted.join(', ')}</p> : null}
            <History review={r} staff />
          </div>
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault()
              mutate.mutate(fields(e.currentTarget))
            }}
          >
            <label className="block text-sm font-medium">
              Criterion
              <select name="criterion" className={input}>
                {r.criteria?.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <TextBox name="quote" label="Exact quotation from the answer" />
            <TextBox name="feedback" label="Decision and explanation" />
            <TextBox name="next_step" label="One concrete revision" />
            <Button disabled={mutate.isPending}>Release feedback</Button>
          </form>
        </div>
      )}
      {mutate.isError && <Alert tone="error">{mutate.error.message}</Alert>}
    </Card>
  )
}
export function ReviewQueue() {
  const { user } = useAuth()
  const queue = useQuery({
    queryKey: ['answerQueue', user?.id],
    queryFn: reviewQueue,
    enabled: !!user?.reviewer_capability,
    refetchInterval: 20000,
  })
  if (!user?.reviewer_capability) return <Alert tone="warning">Reviewer access required.</Alert>
  return (
    <>
      <h1>Answer reviews</h1>
      <p className="text-muted">
        Claim a request to see the answer. Feedback stays separate from exam marks.
      </p>
      {queue.isPending ? (
        <p>Loading requests…</p>
      ) : queue.isError ? (
        <Alert tone="error">Could not load requests.</Alert>
      ) : !queue.data.length ? (
        <Card>No open requests.</Card>
      ) : (
        queue.data.map((r) => <QueueItem key={r.id} r={r} />)
      )}
    </>
  )
}
