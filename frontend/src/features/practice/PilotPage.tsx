import { useQuery, useMutation } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { useState } from 'react'
import { inventory, type Pilot } from '@/api/inventory'
import { startAttempt } from '@/api/attempts'
import { AppShell } from '@/components/layout/AppShell'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { Button } from '@/components/ui/Button'
import { Alert } from '@/components/ui/Alert'
import { practiceErrorMessage } from './errors'

export function PilotPage() {
  const query = useQuery({ queryKey: ['practiceInventory'], queryFn: inventory })
  const navigate = useNavigate()
  const [subject, choose] = useState('')
  const start = useMutation({
    mutationFn: (p: Pilot) =>
      startAttempt({
        mode: 'QUESTION_BANK',
        subject_id: p.subject_id,
        question_ids: [p.question_id],
        timed: false,
      }),
    onSuccess: (r) => navigate('/practice/attempts/' + r.id),
  })
  const data = query.data
  return (
    <AppShell width="max-w-5xl">
      <PageHeader
        overline="Practice"
        title="Guided writing"
        description="Choose an exercise, submit an answer and use the feedback to revise it."
        action={
          <Link className="text-action underline" to="/practice/history">
            My attempts
          </Link>
        }
      />
      <section
        className="rounded-2xl border border-line bg-surface p-5 sm:p-7"
        aria-label="How guided writing works"
      >
        <div className="grid gap-5 md:grid-cols-3">
          {[
            ['Make a case', 'Write a claim, support it with a fact and explain why it matters.'],
            [
              'Inspect the evidence',
              'See the exact words behind a suggestion. Check the linked reading for context.',
            ],
            [
              'Revise your answer',
              'Compare a revised draft with your original answer. Your saved submission stays unchanged.',
            ],
          ].map(([title, detail], i) => (
            <div key={title} className="space-y-2">
              <p className="eyebrow">0{i + 1}</p>
              <h2 className="font-serif text-xl text-heading">{title}</h2>
              <p className="text-sm leading-6 text-muted">{detail}</p>
            </div>
          ))}
        </div>
        <p className="mt-5 border-t border-line pt-4 text-sm text-muted">
          Descriptive answers receive AI practice marks and passage-level feedback. The rubrics are
          AI-assisted and await subject review. Essays and précis receive writing checks.
        </p>
      </section>
      {query.isError ? (
        <Alert tone="error">Could not load the catalogue.</Alert>
      ) : !data ? (
        <p>Loading exercises…</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <label className="min-w-0 max-w-full font-medium">
              Subject{' '}
              <select
                className="mt-1 block max-w-full rounded-md border border-line bg-surface p-2"
                value={subject}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="">All subjects</option>
                {[...new Set(data.choices.map((p) => p.subject))].map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
            <Link className="text-action underline" to="/practice/writing">
              Practise past-paper questions
            </Link>
          </div>
          {start.isError && (
            <Alert tone="error">
              {practiceErrorMessage(start.error)}{' '}
              <Link to="/practice/history" className="underline">
                Check open attempts
              </Link>
            </Alert>
          )}
          {!data.choices.length && <p>No guided exercises in this catalogue.</p>}
          <div className="grid gap-4 sm:grid-cols-2">
            {data.choices
              .filter((p) => !subject || p.subject === subject)
              .map((p) => (
                <Card key={p.question_id} className="flex flex-col items-start gap-3">
                  <p className="eyebrow">
                    {p.subject}
                    {p.year ? ' · Based on ' + p.year + ' Q' + p.number : ''}
                  </p>
                  <h2 className="flex-1 font-serif text-xl leading-snug text-heading wrap-anywhere">
                    {p.title}
                  </h2>
                  <p className="text-sm text-muted">
                    {p.kind === 'DESCRIPTIVE'
                      ? data.model_enabled
                        ? 'AI practice marks · Evidence highlights'
                        : 'AI disabled · writing checks and human review'
                      : 'Writing checks · optional human review'}
                  </p>
                  <Button disabled={start.isPending} onClick={() => start.mutate(p)}>
                    Start exercise
                  </Button>
                </Card>
              ))}
          </div>
          <Card className="space-y-4">
            <h2>Catalogue coverage</h2>
            <p className="text-sm text-muted">
              Paper listings include external archives. Trends uses question tags from FPSC papers
              only. These tags still need subject review. Guided exercises are counted separately.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    {[
                      'Subject',
                      'Notes',
                      'Study guides',
                      'MCQs',
                      'Past questions',
                      'Guided tasks',
                      'Papers',
                    ].map((h) => (
                      <th key={h} className="p-2">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.subjects.map((r) => (
                    <tr className="border-t border-line" key={r.code}>
                      <th className="p-2">{r.subject}</th>
                      {[r.notes, r.exercises, r.mcqs, r.writing, r.pilot, r.years.length].map(
                        (v, i) => (
                          <td key={i} className="p-2 tabular-nums">
                            {v}
                          </td>
                        ),
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary className="cursor-pointer font-medium">
                Paper years and gaps, 2016–2026
              </summary>
              {data.subjects.map((r) => (
                <div className="mt-3 text-sm" key={r.code}>
                  <strong>{r.subject}</strong>
                  <p>
                    Available · {r.years.filter((y) => y >= 2016 && y <= 2026).join(', ') || 'None'}
                  </p>
                  <p>Missing · {r.missing.join(', ') || 'None'}</p>
                  <p>FPSC paper index · {(r.candidate_years ?? []).join(', ') || 'None'}</p>
                </div>
              ))}
            </details>
          </Card>
        </>
      )}
    </AppShell>
  )
}
