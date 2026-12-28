import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { getMyAnalytics } from '@/api/analytics'
import { listMyAttempts } from '@/api/attempts'
import { getNextAction } from '@/api/recommendations'
import { apiGet } from '@/api/client'
import { AppShell } from '@/components/layout/AppShell'
import { useBookmarkList, useSubjects } from '@/features/materials/useMaterials'
import { cardLink } from '@/features/materials/format'
import { useAuth } from './useAuth'

type Overview = {
  answered: number
  pending: number
  last: { id: string; title: string; type: string } | null
}
function Dashboard() {
  const { user } = useAuth()
  const year = user?.preferences?.target_exam_year
  const subjects = useSubjects()
  const saved = useBookmarkList(1, 3)
  const stats = useQuery({
    queryKey: ['home', user?.id],
    queryFn: () => apiGet<Overview>('/me/overview'),
  })
  const recent = useQuery({
    queryKey: ['home-history', user?.id],
    queryFn: () => listMyAttempts({ page_size: 4 }),
  })
  const active = useQuery({
    queryKey: ['home-open', user?.id],
    queryFn: () => listMyAttempts({ status: 'IN_PROGRESS', page_size: 1 }),
  })
  const next = useQuery({ queryKey: ['home-next', user?.id], queryFn: () => getNextAction() })
  const analytics = useQuery({
    queryKey: ['home-metrics', user?.id],
    queryFn: () => getMyAnalytics({}),
  })
  const accuracy = analytics.data?.by_method.objective
  const trend =
    analytics.data?.over_time.filter((p) => p.method_family === 'OBJECTIVE').slice(-6) ?? []
  const current = active.data?.items[0],
    last = stats.data?.last
  const item = next.data?.item,
    reading = item?.resources[0]
  const name = (id: string) => subjects.data?.find((s) => s.id === id)?.name ?? 'Practice'
  const states: Record<string, string> = {
    IN_PROGRESS: 'In progress',
    SUBMITTED: 'Submitted',
    EVALUATING: 'Checking answers',
    COMPLETED: 'Checked',
    COMPLETED_PARTIAL: 'Includes unmarked work',
    EVALUATION_FAILED: 'Check unavailable',
  }
  const failed = [stats, recent, active, next, analytics, saved, subjects].filter((q) => q.isError)
  return (
    <>
      <div>
        <p className="eyebrow">
          {new Date().toLocaleDateString('en-GB', {
            weekday: 'long',
            month: 'long',
            day: 'numeric',
          })}
          {year ? ' · CSS ' + year : ''}
        </p>
        <h1 className="mt-2">Welcome, {user?.name}</h1>
      </div>
      {failed.length > 0 && (
        <p role="alert">
          Some study details are unavailable.{' '}
          <button className="underline" onClick={() => failed.forEach((x) => void x.refetch())}>
            Retry
          </button>
        </p>
      )}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel focus-panel">
          <p className="eyebrow mb-4">Continue studying</p>
          <h2>
            {current ? name(current.subject_id) : (last?.title ?? 'Build your practice routine')}
          </h2>
          <p>
            {current
              ? 'In progress · ' +
                current.question_count +
                ' questions. Resume from your saved answers.'
              : last
                ? 'Pick up your most recent reading.'
                : 'Choose a subject and answer a short set of questions to see where to focus.'}
          </p>
          {active.isPending ? (
            <p role="status">Checking saved work…</p>
          ) : (
            <Link
              to={
                current
                  ? '/practice/attempts/' + current.id
                  : last
                    ? (last.type === 'VIDEO' ? '/lectures/' : '/study/materials/') + last.id
                    : '/practice'
              }
            >
              {current
                ? 'Resume attempt'
                : last
                  ? 'Continue reading'
                  : recent.data?.total
                    ? 'Start practice'
                    : 'Start your first quiz'}{' '}
              →
            </Link>
          )}
        </section>
        <section className="panel">
          <p className="eyebrow mb-4">Recommended next step</p>
          <h2>{item?.topic_name ?? 'Choose a subject'}</h2>
          <p className="text-muted mb-4">
            {next.isPending
              ? 'Finding study material…'
              : next.data?.cold_start
                ? 'Start with the syllabus. As you complete scored practice, your suggestions will reflect your results.'
                : item?.evidence_count
                  ? 'Based on ' +
                    item.evidence_count +
                    ' practice observations in ' +
                    item.subject_name +
                    '.'
                  : next.data?.message}
          </p>
          <Link
            className="line-link"
            to={
              reading
                ? (reading.type === 'VIDEO' ? '/lectures/' : '/study/materials/') + reading.id
                : '/recommendations'
            }
          >
            {reading?.title ?? 'What to study next'}
          </Link>
        </section>
      </div>
      <section
        className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-sage px-6 py-5"
        aria-label="Writing practice"
      >
        <div className="max-w-2xl">
          <h2 className="font-serif text-2xl">Practise a written answer</h2>
          <p className="mt-1 text-sm leading-6 text-muted">
            Review highlighted claims, check the reading and compare a revision without changing
            your original submission.
          </p>
        </div>
        <Link
          className="inline-flex min-h-11 items-center rounded-lg bg-action px-4 font-medium text-on-action"
          to="/practice/guided"
        >
          Open guided writing
        </Link>
      </section>
      <div className="metrics">
        <Link className="panel metric" to="/practice/history">
          <span className="eyebrow">Questions answered</span>
          <strong>{stats.data?.answered ?? '—'}</strong>
          <p>Across submitted attempts</p>
        </Link>
        <Link className="panel metric" to="/progress">
          <span className="eyebrow">Objective accuracy</span>
          <strong>
            {accuracy?.attempted
              ? Math.round((100 * accuracy.correct) / accuracy.attempted) + '%'
              : '—'}
          </strong>
          <p>
            {accuracy?.attempted
              ? accuracy.correct + ' of ' + accuracy.attempted + ' fully correct'
              : 'No scored questions yet'}
          </p>
        </Link>
        <Link className="panel metric" to="/practice/history">
          <span className="eyebrow">Reviews pending</span>
          <strong>{stats.data?.pending ?? '—'}</strong>
          <p>Waiting or assigned</p>
        </Link>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel">
          <h2>Recent attempts</h2>
          {recent.data?.items.map((a) => (
            <Link className="line-link" key={a.id} to={'/practice/attempts/' + a.id}>
              {name(a.subject_id)}
              <small className="text-muted">
                {a.started_at &&
                  new Date(a.started_at).toLocaleString('en-GB', {
                    day: 'numeric',
                    month: 'short',
                    hour: '2-digit',
                    minute: '2-digit',
                  })}{' '}
                · {states[a.status] ?? a.status}
              </small>
            </Link>
          ))}
          {recent.data?.total === 0 && (
            <p className="mb-4">Your first practice set will appear here.</p>
          )}
          <Link className="line-link" to="/practice/guided">
            Guided writing
          </Link>
          <Link className="line-link" to="/practice/history">
            All attempts
          </Link>
        </section>
        <section className="panel">
          <h2>Weekly progress</h2>
          {trend.length ? (
            <>
              <p className="text-muted mb-3">
                Objective marks by week starting {trend[0]?.week} through {trend.at(-1)?.week}
              </p>
              {trend.map((p) => (
                <div key={p.week} className="flex items-center gap-2 text-sm">
                  <span>{p.week}</span>
                  <progress className="min-w-0 flex-1 accent-action" value={p.pct} max={100} />
                  <span>
                    {p.pct}% · {p.n} scored
                  </span>
                </div>
              ))}
            </>
          ) : (
            <p className="text-muted mb-4">
              Complete a scored quiz to see weekly marks. Advisory writing stays separate.
            </p>
          )}
          <Link className="line-link" to="/progress">
            My progress
          </Link>
          <Link className="line-link" to="/recommendations">
            What to study next
          </Link>
        </section>
        <section className="panel">
          <h2>Saved resources</h2>
          {saved.data?.items.map((x) => (
            <Link className="line-link" key={x.id} to={cardLink(x)}>
              {x.title}
            </Link>
          ))}
          <Link className="line-link" to="/study/bookmarks">
            All bookmarks
          </Link>
        </section>
        <section className="panel">
          <h2>Explore</h2>
          <Link className="line-link" to="/study/past-papers">
            Browse past papers
          </Link>
          <Link className="line-link" to="/lectures">
            Watch lectures
          </Link>
          <Link className="line-link" to="/assistant">
            Ask the assistant
          </Link>
          <Link className="line-link" to="/account">
            Your profile and account
          </Link>
        </section>
      </div>
    </>
  )
}
export function HomePage() {
  const { user } = useAuth()
  return (
    <AppShell>
      {user?.role === 'STUDENT' ? (
        <Dashboard />
      ) : (
        <>
          <h1>Welcome, {user?.name}</h1>
          <section className="panel focus-panel">
            <h2>Administration</h2>
            <Link to="/admin">Manage content</Link>
          </section>
          <Link className="line-link" to="/account">
            Your profile and account
          </Link>
        </>
      )}
    </AppShell>
  )
}
