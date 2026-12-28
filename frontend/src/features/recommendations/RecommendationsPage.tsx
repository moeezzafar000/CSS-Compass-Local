import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { QUESTION_TYPES } from '@/api/admin'
import { getRecommendations } from '@/api/recommendations'
import { AppShell } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { choices } from '@/features/admin/format'
import { useSubjects } from '@/features/materials/useMaterials'
import { Failed, Loading } from '@/features/progress/LoadStates'
import { useDebounced } from '@/features/progress/useAnalytics'

import { ConceptReviewList } from './ConceptReviews'
import { RecommendationCard } from './RecommendationCard'

/** SCR-05 "What to study next" (API-20). Guidance only, never a prediction. */
export function RecommendationsPage() {
  const [filtering, setFiltering] = useState(false)
  const [subject, setSubject] = useState('')
  const [questionType, setQuestionType] = useState('')
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())
  const subjects = useSubjects()
  const filters = useDebounced({
    subject_id: subject || undefined,
    question_type: questionType || undefined,
  })
  const query = useQuery({
    queryKey: ['me', 'recommendations', filters],
    queryFn: ({ signal }) => getRecommendations(filters, signal),
  })
  const visible = query.data?.items.filter((item) => !dismissed.has(item.topic_id)) ?? []

  function card(item: (typeof visible)[number], index: number) {
    return (
      <RecommendationCard
        key={item.topic_id}
        item={item}
        position={index + 1}
        onDismiss={() => setDismissed(new Set(dismissed).add(item.topic_id))}
      />
    )
  }
  return (
    <AppShell>
      <PageHeader
        overline="Progress"
        title="What to study next"
        action={
          <Button
            variant="secondary"
            onClick={() => setFiltering(!filtering)}
            aria-expanded={filtering}
          >
            Filters{subject || questionType ? ' · Active' : ''}
          </Button>
        }
      />
      {filtering && (
        <div className="panel space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <SelectField
              label="Subject"
              value={subject}
              options={[
                { value: '', label: 'All subjects' },
                ...(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name })),
              ]}
              error={subjects.isError ? 'The subject list could not be loaded.' : undefined}
              onChange={(e) => setSubject(e.target.value)}
            />
            <SelectField
              label="Question type"
              value={questionType}
              options={choices(QUESTION_TYPES, 'All types')}
              onChange={(e) => setQuestionType(e.target.value)}
            />
          </div>
          <Button
            variant="ghost"
            onClick={() => {
              setSubject('')
              setQuestionType('')
            }}
          >
            Clear filters
          </Button>
        </div>
      )}
      {query.isPending && <Loading />}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {query.isSuccess && (
        <div className="space-y-5">
          {visible.length === 0 && (
            <p className="panel">
              {query.data.items.length
                ? 'All suggestions are hidden.'
                : query.data.message.includes('strong')
                  ? query.data.message
                  : 'No study material is published for this selection yet.'}
            </p>
          )}
          {visible[0] && card(visible[0], 0)}
          {dismissed.size > 0 && (
            <Button variant="ghost" onClick={() => setDismissed(new Set())}>
              Restore dismissed topics ({dismissed.size})
            </Button>
          )}
          {query.data.cold_start && visible.length === 0 && (
            <p className="text-sm text-muted">
              Topics follow syllabus order until there are objective or reviewer marks in this
              selection.
            </p>
          )}
          {visible.length > 1 && (
            <section className="space-y-3">
              <h2>After that</h2>
              <div className="grid gap-4 xl:grid-cols-2">
                {visible.slice(1).map((item, i) => card(item, i + 1))}
              </div>
            </section>
          )}
          <ConceptReviewList reviews={query.data.concept_reviews ?? []} />
          <footer className="space-y-3 border-t border-line pt-4">
            <details className="text-sm text-muted">
              <summary className="cursor-pointer font-semibold">How topics are selected</summary>
              <p className="mt-2">
                {query.data.message} This list includes topics with available readings. Progress can
                also suggest practice without a reading. Each method uses up to five distinct
                questions. Writing estimates are separate.
              </p>
            </details>
            <p className="text-[13px] text-muted">
              {query.data.snapshot_id ? (
                <>
                  Saved with the evidence used at the time.{' '}
                  <Link
                    to={`/recommendations/records/${query.data.snapshot_id}`}
                    className="underline underline-offset-2"
                  >
                    Open this record
                  </Link>
                  {' · '}
                </>
              ) : null}
              <Link to="/recommendations/records" className="underline underline-offset-2">
                Earlier suggestions
              </Link>
            </p>
          </footer>
        </div>
      )}
    </AppShell>
  )
}
