import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { startAttempt } from '@/api/attempts'
import { listWritingPractice } from '@/api/writingPractice'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { Pager } from '@/features/admin/Pager'
import { useSubjects } from '@/features/materials/useMaterials'
import { Loading } from '@/features/progress/LoadStates'

import { practiceErrorMessage } from './errors'

const PAGE_SIZE = 10

/**
 * Past-paper writing practice (D60). Each question is written for this project from a summary
 * of a past-paper question, never the paper's own wording. Answers are saved but never marked
 * and get no AI feedback; the screen says so before the student starts.
 */
export function WritingPracticePage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const subjectId = params.get('subject') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const subjects = useSubjects()
  const list = useQuery({
    queryKey: ['practice', 'writing', subjectId, page],
    queryFn: ({ signal }) =>
      listWritingPractice(
        { subject_id: subjectId || undefined, page, page_size: PAGE_SIZE },
        signal,
      ),
    placeholderData: keepPreviousData,
  })
  const start = useMutation({
    mutationFn: (questionId: string) =>
      startAttempt({
        mode: 'QUESTION_BANK',
        subject_id: list.data!.items.find((i) => i.question_id === questionId)!.subject_id,
        question_ids: [questionId],
        timed: false,
      }),
    onSuccess: (attempt) => navigate(`/practice/attempts/${attempt.id}`),
  })

  return (
    <AppShell width="max-w-4xl">
      <PageHeader
        overline="Practice"
        title="Past-paper writing practice"
        description="Write an answer to a question based on a past paper, then compare it with the original paper yourself."
        action={
          <Link to="/practice" className="font-medium text-action underline">
            Other practice
          </Link>
        }
      />
      <p className="mb-4">
        <Link className="font-medium text-action underline" to="/practice/pilot">
          Try the separate writing pilot with feedback →
        </Link>
      </p>
      <Alert tone="info">
        <span className="block font-medium">No mark and no AI feedback</span>
        These questions were written by an AI for this project from a summary of each paper
        question. They are not the exact FPSC wording and have not been checked by a subject expert.
        Your answer is saved, but it is not marked.
      </Alert>
      <div className="mt-4 max-w-xs">
        <SelectField
          label="Subject"
          value={subjectId}
          options={[
            { value: '', label: 'All subjects' },
            ...(subjects.data ?? []).map((x) => ({ value: x.id, label: x.name })),
          ]}
          onChange={(e) => {
            const next = new URLSearchParams()
            if (e.target.value) next.set('subject', e.target.value)
            setParams(next)
          }}
        />
      </div>
      {start.isError && (
        <div className="mt-4">
          <Alert tone="error">{practiceErrorMessage(start.error)}</Alert>
        </div>
      )}
      {list.isPending ? (
        <Loading />
      ) : list.isError ? (
        <div className="mt-4">
          <Alert tone="error">{practiceErrorMessage(list.error)}</Alert>
        </div>
      ) : list.data.items.length === 0 ? (
        <p className="mt-6 text-muted">No writing practice questions are available yet.</p>
      ) : (
        <>
          <ul className="mt-6 space-y-4">
            {list.data.items.map((item) => (
              <li key={item.question_id}>
                <Card className="space-y-3">
                  <p className="eyebrow">{item.label}</p>
                  <p className="font-serif text-xl text-heading">{item.prompt}</p>
                  <p className="text-[13px] text-muted">{item.notice}</p>
                  <div className="flex flex-wrap items-center gap-4">
                    <Button
                      disabled={start.isPending}
                      onClick={() => start.mutate(item.question_id)}
                    >
                      Write an answer
                    </Button>
                    <a
                      href={item.paper_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[15px] font-medium text-action underline"
                    >
                      Original paper
                      {item.paper_kind === 'THIRD_PARTY' ? ' (third-party copy)' : ''}
                    </a>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
          <Pager
            page={page}
            pageSize={PAGE_SIZE}
            total={list.data.total}
            onPage={(p) => {
              const next = new URLSearchParams(params)
              next.set('page', String(p))
              setParams(next)
            }}
          />
        </>
      )}
    </AppShell>
  )
}
