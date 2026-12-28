import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'

import { listMyAttempts } from '@/api/attempts'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { ButtonLink } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { Pager } from '@/features/admin/Pager'
import { label } from '@/features/admin/format'
import { useSubjects } from '@/features/materials/useMaterials'
import { Loading } from '@/features/progress/LoadStates'

import { practiceErrorMessage } from './errors'

const PAGE_SIZE = 20
const STATUSES = [
  'IN_PROGRESS',
  'SUBMITTED',
  'EVALUATING',
  'COMPLETED',
  'COMPLETED_PARTIAL',
  'EVALUATION_FAILED',
]

const when = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' }).format

/** SCR-08 My attempts (API-40). A mark appears only once the server has marked the attempt. */
export function HistoryPage() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const subjects = useSubjects()
  const list = useQuery({
    queryKey: ['me', 'attempts', status, page],
    queryFn: ({ signal }) =>
      listMyAttempts({ status: status || undefined, page, page_size: PAGE_SIZE }, signal),
    placeholderData: keepPreviousData,
  })

  function update(next: Record<string, string>) {
    const copy = new URLSearchParams(params)
    for (const [k, v] of Object.entries(next)) {
      if (v) copy.set(k, v)
      else copy.delete(k)
    }
    setParams(copy)
  }

  return (
    <AppShell width="max-w-4xl">
      <PageHeader
        overline="Practice"
        title="My attempts"
        action={<ButtonLink to="/practice">Start practice</ButtonLink>}
      />
      <div className="max-w-xs">
        <SelectField
          label="Status"
          value={status}
          options={[
            { value: '', label: 'All attempts' },
            ...STATUSES.map((s) => ({ value: s, label: label(s) })),
          ]}
          onChange={(e) => update({ status: e.target.value, page: '' })}
        />
      </div>
      {list.isPending && <Loading />}
      {list.isError && <Alert tone="error">{practiceErrorMessage(list.error)}</Alert>}
      {list.data && list.data.items.length === 0 && (
        <p className="text-muted">No attempts yet. Start a practice session to see it here.</p>
      )}
      {list.data && list.data.items.length > 0 && (
        <>
          <ul className="rounded-lg border border-line bg-surface">
            {list.data.items.map((a) => (
              <li key={a.id} className="border-b border-line last:border-b-0">
                <Link
                  to={`/practice/attempts/${a.id}`}
                  className="flex flex-wrap items-center gap-x-6 gap-y-1 px-5 py-4 hover:bg-sage/40"
                >
                  <span className="min-w-0 basis-full wrap-anywhere sm:flex-1">
                    <span className="block font-medium text-heading">
                      {subjects.data?.find((s) => s.id === a.subject_id)?.name ?? 'Subject'} ·{' '}
                      {a.mode === 'MOCK_PAPER' ? 'Practice paper' : label(a.mode)}
                    </span>
                    <span className="block text-[13px] text-muted">
                      {a.started_at ? when(new Date(a.started_at)) : 'Earlier'} · {a.question_count}{' '}
                      {a.question_count === 1 ? 'question' : 'questions'}
                    </span>
                  </span>
                  <span className="text-[13px] text-muted">{label(a.status)}</span>
                  <span className="ml-auto whitespace-nowrap text-right font-medium tabular-nums">
                    {a.overall_mark === null ? 'Not marked' : `${a.overall_mark} / ${a.max_mark}`}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <Pager
            page={page}
            pageSize={PAGE_SIZE}
            total={list.data.total}
            onPage={(p) => update({ page: p > 1 ? String(p) : '' })}
          />
        </>
      )}
    </AppShell>
  )
}
