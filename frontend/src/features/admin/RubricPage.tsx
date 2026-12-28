import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { getRubric, reviseRubric, type RubricDetail, type RubricUpdate } from '@/api/admin'
import { getSubjects } from '@/api/materials'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'

import { adminErrorMessage, isConflict } from './errors'
import { label } from './format'
import { LoadError } from './LoadError'
import { ReviewActions } from './ReviewActions'
import { RubricForm } from './RubricForm'
import { initialRubric, toRevision } from './rubricValues'
import { RubricView } from './RubricView'
import { useReview } from './useReview'

export function RubricPage() {
  const { id = '' } = useParams()
  const rubric = useQuery({
    queryKey: ['admin', 'rubric', id],
    queryFn: ({ signal }) => getRubric(id, signal),
  })
  const subjects = useQuery({
    queryKey: ['subjects'],
    queryFn: ({ signal }) => getSubjects(signal),
  })
  return (
    <>
      <Link
        to="/admin/rubrics"
        className="text-sm font-medium text-action underline underline-offset-2"
      >
        Back to rubrics
      </Link>
      {rubric.isPending && <p role="status">Loading…</p>}
      {rubric.isError && <LoadError error={rubric.error} onRetry={() => rubric.refetch()} />}
      {rubric.data && subjects.isError && (
        <LoadError error={subjects.error} onRetry={() => subjects.refetch()} />
      )}
      {rubric.data && subjects.data && (
        <Rubric key={rubric.data.id} rubric={rubric.data} subjects={subjects.data} />
      )}
    </>
  )
}

function Rubric({
  rubric,
  subjects,
}: {
  rubric: RubricDetail
  subjects: { id: string; code: string; name: string }[]
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  // Holds the version being revised, so a background reload cannot change it mid-edit.
  const [editing, setEditing] = useState<RubricDetail | null>(null)
  const review = useReview('rubric')
  const revise = useMutation({
    mutationFn: (body: RubricUpdate) => reviseRubric(rubric.id, body),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      setEditing(null)
      navigate(`/admin/rubrics/${saved.id}`, {
        state: { notice: `Saved as draft version ${saved.version}.` },
      })
    },
  })

  function stop() {
    setEditing(null)
    revise.reset()
    void queryClient.invalidateQueries({ queryKey: ['admin'] })
  }

  return (
    <>
      <h1>
        {rubric.title}, version {rubric.version}
      </h1>
      <p className="text-sm text-muted">Status: {label(rubric.status)}</p>
      {review.isError && <Alert tone="error">{adminErrorMessage(review.error)}</Alert>}
      {editing ? (
        <>
          <Button variant="secondary" onClick={stop}>
            {isConflict(revise.error) ? 'Discard and reload' : 'Cancel'}
          </Button>
          <RubricForm
            initial={initialRubric(editing)}
            subjects={subjects}
            typeLocked
            submitText="Save new version"
            saving={revise.isPending}
            saveError={revise.error}
            onSubmit={(values) => {
              const changes = toRevision(values, editing)
              if (!changes) return 'Nothing has changed.'
              revise.mutate(changes)
            }}
          />
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {/* A version under review must be approved or rejected before it can be revised. */}
            {rubric.status !== 'PENDING_REVIEW' && (
              <Button variant="secondary" onClick={() => setEditing(rubric)}>
                Revise
              </Button>
            )}
            <ReviewActions
              key={rubric.revision}
              status={rubric.status}
              name={`version ${rubric.version}`}
              busy={review.isPending}
              onDecide={(decision, reason) =>
                review.mutate({ id: rubric.id, revision: rubric.revision, decision, reason })
              }
            />
          </div>
          <RubricView rubric={rubric} subject={subjects.find((s) => s.id === rubric.subject_id)} />
        </>
      )}
    </>
  )
}
