import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { apiGet } from '@/api/client'
import { reviewQueue } from '@/api/answerReviews'
import { useAuth } from '@/features/auth/useAuth'

type Entry = {
  kind: string
  at: string | null
  subject: string
  status: string
  title: string
  to: string
}
type Overview = {
  pending: number
  published: number
  students: number
  queue: Entry[]
  changes: Entry[]
  worker: string
  model: string
  search: string
  indexed: number
  unmapped: number
}
function rows(entries: Entry[]) {
  return entries.map((x) => (
    <Link key={x.to} to={x.to} className="line-link">
      <span>
        <small className="block text-muted">
          {x.kind} · {x.subject} · {x.status.replaceAll('_', ' ').toLowerCase()} ·{' '}
          {x.at?.slice(0, 10)}
        </small>
        {x.title}
      </span>
    </Link>
  ))
}
export function AdminHome() {
  const { user } = useAuth()
  const overview = useQuery({
    queryKey: ['admin', 'overview'],
    queryFn: () => apiGet<Overview>('/admin/overview'),
    refetchInterval: 20000,
  })
  const queue = useQuery({
    queryKey: ['answerQueue', user?.id],
    queryFn: reviewQueue,
    enabled: !!user?.reviewer_capability,
    refetchInterval: 20000,
  })
  const d = overview.data
  return (
    <>
      <p className="eyebrow">Administration</p>
      <h1>Academic overview</h1>
      {overview.isError ? (
        <p role="alert">
          Unable to load activity.{' '}
          <button className="underline" onClick={() => overview.refetch()}>
            Retry
          </button>
        </p>
      ) : !d ? (
        <p role="status">Loading activity…</p>
      ) : (
        <>
          <div className="metrics">
            <Link className="panel metric" to="#attention">
              <span className="eyebrow">Approvals</span>
              <strong>{d.pending}</strong>
              <p>Materials, questions and rubrics</p>
            </Link>
            {user?.reviewer_capability && (
              <Link className="panel metric" to="/admin/answer-reviews">
                <span className="eyebrow">Written reviews</span>
                <strong>{queue.data?.length ?? '—'}</strong>
                <p>{queue.isError ? 'Unable to read queue' : 'Open to you or assigned to you'}</p>
              </Link>
            )}
            <Link className="panel metric" to="/admin/materials?status=PUBLISHED">
              <span className="eyebrow">Published</span>
              <strong>{d.published}</strong>
              <p>Learning materials</p>
            </Link>
            <Link className="panel metric" to="/admin/analytics">
              <span className="eyebrow">Active students</span>
              <strong>{d.students}</strong>
              <p>Study activity or attempt in 30 days</p>
            </Link>
          </div>
          <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
            <section className="panel" id="attention">
              <h2>Needs attention</h2>
              {!d.queue.length && (
                <p className="mb-4 text-muted">No academic content is waiting for approval.</p>
              )}
              {rows(d.queue)}
              {queue.data?.slice(0, 4).map((x) => (
                <Link className="line-link" key={x.id} to="/admin/answer-reviews">
                  {x.kind} · {x.state.toLowerCase()} · {x.created_at.slice(0, 10)}
                </Link>
              ))}
              <Link className="line-link" to="/admin/paper-inventory">
                {d.unmapped} published papers without question maps
              </Link>
              <Link className="line-link" to="/admin/current-affairs">
                Review current affairs
              </Link>
            </section>
            <section className="panel focus-panel">
              <p className="eyebrow mb-3">Editorial desk</p>
              <h2>Create a draft</h2>
              <p>Check your sources and submit the draft for review before publication.</p>
              <div className="flex flex-wrap gap-x-2">
                <Link to="/admin/materials/new">Material</Link>
                <Link to="/admin/questions/new">Question</Link>
                <Link to="/admin/rubrics/new">Rubric</Link>
              </div>
            </section>
            <section className="panel">
              <h2>Recently updated</h2>
              {rows(d.changes)}
            </section>
            <section className="panel">
              <h2>Service status</h2>
              {Object.entries({
                Database: 'Connected',
                'Feedback worker': d.worker,
                'Language model': d.model,
                'Search index': d.search,
                'Indexed resources': d.indexed,
              }).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-t border-line py-3">
                  <span>{k}</span>
                  <strong>{v}</strong>
                </div>
              ))}
            </section>
          </div>
        </>
      )}
    </>
  )
}
