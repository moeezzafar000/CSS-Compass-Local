import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { ApiError } from '@/api/client'
import { startAttempt, type AttemptMode } from '@/api/attempts'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { useSubjects, useTopics } from '@/features/materials/useMaterials'

import { ChoiceCard } from './ChoiceCard'
import { practiceErrorMessage } from './errors'
import { MarkingModes } from './MarkingModes'
import { PaperPreviewCard } from './PaperPreviewCard'

const COUNTS = [5, 10, 20, 30, 50].map((n) => ({ value: String(n), label: `${n} questions` }))

/** SCR-06 Start a practice session (API-14). The server picks the questions and the time limit. */
export function PracticeSetupPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [mock, setMock] = useState(false)
  const [subjectId, setSubjectId] = useState(params.get('subject') ?? '')
  // A link from a lecture or a suggestion may name several topics: `?topic=a&topic=b`.
  const [topicIds, setTopicIds] = useState<string[]>(() => [...new Set(params.getAll('topic'))])
  const [timed, setTimed] = useState(false)
  const [count, setCount] = useState('10')
  const subjects = useSubjects()
  const topics = useTopics(subjectId)
  const subject = subjects.data?.find((s) => s.id === subjectId)

  const start = useMutation({
    mutationFn: () => {
      if (mock) return startAttempt({ mode: 'MOCK_PAPER', subject_id: subjectId, timed: true })
      const mode: AttemptMode = topicIds.length ? 'TOPIC' : 'QUESTION_BANK'
      return startAttempt({
        mode,
        subject_id: subjectId,
        topic_ids: mode === 'TOPIC' ? topicIds : undefined,
        question_count: Number(count),
        timed,
      })
    },
    onSuccess: (attempt) => navigate(`/practice/attempts/${attempt.id}`),
  })

  function toggleTopic(id: string) {
    setTopicIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]))
  }

  const active = start.error instanceof ApiError && start.error.code === 'ATTEMPT_ACTIVE'

  return (
    <AppShell>
      <PageHeader
        overline="Practice"
        title="Start a practice session"
        description="Choose what to practise. Only published questions are used, and answers stay hidden until your attempt closes."
        action={
          <span className="flex flex-wrap gap-4">
            <Link to="/practice/guided" className="font-medium text-action underline">
              Guided writing
            </Link>
            <Link to="/practice/writing" className="font-medium text-action underline">
              Past-paper writing practice
            </Link>
            <Link to="/practice/history" className="font-medium text-action underline">
              My attempts
            </Link>
          </span>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <form
          className="space-y-8"
          onSubmit={(e) => {
            e.preventDefault()
            start.mutate()
          }}
        >
          <Card className="space-y-8">
            <fieldset className="space-y-3">
              <legend className="font-serif text-2xl text-heading">1 Mode</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                <ChoiceCard
                  name="mode"
                  value="set"
                  checked={!mock}
                  onChange={() => setMock(false)}
                  title="Practice set"
                >
                  Quick practice. Choose a subject, topics and a timer.
                </ChoiceCard>
                <ChoiceCard
                  name="mode"
                  value="mock"
                  checked={mock}
                  onChange={() => setMock(true)}
                  title="Practice paper"
                >
                  Timed paper with section limits. Check the layout and available marks below.
                </ChoiceCard>
              </div>
            </fieldset>

            <fieldset className="space-y-3">
              <legend className="font-serif text-2xl text-heading">2 Subject</legend>
              {subjects.isError && (
                <Alert tone="error">{practiceErrorMessage(subjects.error)}</Alert>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                {subjects.data?.map((s) => (
                  <ChoiceCard
                    key={s.id}
                    name="subject"
                    value={s.id}
                    checked={subjectId === s.id}
                    onChange={() => {
                      setSubjectId(s.id)
                      setTopicIds([])
                    }}
                    title={s.name}
                  >
                    {s.available_content_count} published items
                  </ChoiceCard>
                ))}
              </div>
            </fieldset>

            {!mock && subjectId && (
              <fieldset className="space-y-3">
                <legend className="font-serif text-2xl text-heading">3 Topics</legend>
                <p className="text-[13px] text-muted">Leave all unticked to mix topics.</p>
                {topics.data?.map((t) => (
                  <label key={t.id} className="flex items-center gap-3 text-[15px]">
                    <input
                      type="checkbox"
                      checked={topicIds.includes(t.id)}
                      onChange={() => toggleTopic(t.id)}
                    />
                    {t.name}
                  </label>
                ))}
              </fieldset>
            )}

            {mock && (
              <fieldset className="space-y-3">
                <legend className="font-serif text-2xl text-heading">3 The paper</legend>
                <PaperPreviewCard subjectId={subjectId} />
              </fieldset>
            )}

            {!mock && (
              <fieldset className="space-y-3">
                <legend className="font-serif text-2xl text-heading">4 Timing and length</legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  <ChoiceCard
                    name="timing"
                    value="timed"
                    checked={timed}
                    onChange={() => setTimed(true)}
                    title="Timed"
                  >
                    The server sets the time from the questions picked, at the exam pace.
                  </ChoiceCard>
                  <ChoiceCard
                    name="timing"
                    value="untimed"
                    checked={!timed}
                    onChange={() => setTimed(false)}
                    title="Untimed"
                  >
                    Take as long as you need.
                  </ChoiceCard>
                </div>
                <div className="max-w-xs">
                  <SelectField
                    label="Number of questions"
                    hint="You may get fewer questions if this topic has a smaller question bank."
                    value={count}
                    options={COUNTS}
                    onChange={(e) => setCount(e.target.value)}
                  />
                </div>
              </fieldset>
            )}
          </Card>
          {start.isError && (
            <Alert tone="error">
              {practiceErrorMessage(start.error)}{' '}
              {active && (
                <Link to="/practice/history?status=IN_PROGRESS" className="font-semibold underline">
                  Find your open attempt
                </Link>
              )}
            </Alert>
          )}
        </form>

        <aside className="space-y-4">
          <Card className="space-y-3">
            <p className="eyebrow">Your session</p>
            <dl className="space-y-2 text-[15px]">
              <Row term="Subject" value={subject?.name ?? 'Not chosen'} />
              <Row
                term="Topics"
                value={mock ? 'Mixed' : topicIds.length ? `${topicIds.length} selected` : 'Mixed'}
              />
              <Row term="Questions" value={mock ? 'As the paper sets' : 'Up to ' + count} />
              <Row term="Time" value={mock ? 'Paper time' : timed ? 'Timed' : 'Untimed'} />
            </dl>
            <Button
              className="w-full"
              disabled={!subjectId || start.isPending}
              onClick={() => start.mutate()}
            >
              {start.isPending ? 'Starting…' : mock ? 'Start practice paper' : 'Start practice'}
            </Button>
            <p className="text-[13px] text-muted">
              Each answer is saved as you give it. If you lose connection, you can resume where you
              stopped.
            </p>
          </Card>
          <MarkingModes />
          <Alert tone="info">
            <strong>Practice, not a prediction.</strong> Results show how you did on these questions
            only. They do not predict your exam result.
          </Alert>
        </aside>
      </div>
    </AppShell>
  )
}

function Row({ term, value }: { term: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 border-b border-line pb-2 last:border-b-0">
      <dt className="text-muted">{term}</dt>
      <dd className="text-right text-ink">{value}</dd>
    </div>
  )
}
