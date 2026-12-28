import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { QUESTION_TYPES } from '@/api/admin'
import { getRecommendations } from '@/api/recommendations'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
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

  return (
    <AppShell width="max-w-4xl">
      <PageHeader
        overline="Progress"
        title="What to study next"
        description="Suggestions come from your own marked practice and the approved syllabus. They are study guidance only, not a prediction of any exam result."
      />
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
      {query.isPending && <Loading />}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {query.isSuccess && (
        <div className="space-y-4">
          <Alert tone="info">
            {query.data.message} Your scored practice guides this list. Written feedback appears
            separately below.
          </Alert>
          <p className="text-[13px] text-muted">
            {query.data.snapshot_id ? (
              <>
                This answer is saved, so you can see later why each suggestion was made.{' '}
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
          <h2>Suggested for this week</h2>
          {visible.length === 0 ? (
            <p className="text-muted">
              {query.data.items.length === 0
                ? 'No study material is published for this selection yet.'
                : 'You have dismissed every suggestion. Change a filter or reload to see them again.'}
            </p>
          ) : (
            visible.map((item, index) => (
              <RecommendationCard
                key={item.topic_id}
                item={item}
                position={index + 1}
                onDismiss={() => setDismissed(new Set(dismissed).add(item.topic_id))}
              />
            ))
          )}
          <ConceptReviewList reviews={query.data.concept_reviews ?? []} />
        </div>
      )}
    </AppShell>
  )
}
