import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { getQuestion, reviseQuestion, type QuestionDetail, type QuestionUpdate } from '@/api/admin'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'

import { adminErrorMessage, isConflict } from './errors'
import { label } from './format'
import { LoadError } from './LoadError'
import { QuestionForm } from './QuestionForm'
import { initialQuestion, toRevision } from './questionValues'
import { QuestionView } from './QuestionView'
import { ReviewActions } from './ReviewActions'
import { useReview } from './useReview'

export function QuestionPage() {
  const { id = '' } = useParams()
  const question = useQuery({
    queryKey: ['admin', 'question', id],
    queryFn: ({ signal }) => getQuestion(id, signal),
  })
  return (
    <>
      <Link
        to="/admin/questions"
        className="text-sm font-medium text-action underline underline-offset-2"
      >
        Back to questions
      </Link>
      {question.isPending && <p role="status">Loading…</p>}
      {question.isError && <LoadError error={question.error} onRetry={() => question.refetch()} />}
      {question.data && <Question key={question.data.id} question={question.data} />}
    </>
  )
}

function Question({ question }: { question: QuestionDetail }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  // Holds the version being revised, so a background reload cannot change it mid-edit.
  const [editing, setEditing] = useState<QuestionDetail | null>(null)
  const review = useReview('question')
  const revise = useMutation({
    mutationFn: (body: QuestionUpdate) => reviseQuestion(question.id, body),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      setEditing(null)
      const notice = `Saved as draft version ${saved.version}.`
      navigate(`/admin/questions/${saved.id}`, { state: { notice } })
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
        {label(question.type)} question, version {question.version}
      </h1>
      <p className="text-sm text-muted">Status: {label(question.status)}</p>
      {review.isError && <Alert tone="error">{adminErrorMessage(review.error)}</Alert>}
      {editing ? (
        <>
          <Button variant="secondary" onClick={stop}>
            {isConflict(revise.error) ? 'Discard and reload' : 'Cancel'}
          </Button>
          <QuestionForm
            initial={initialQuestion(editing)}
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
            {question.status !== 'PENDING_REVIEW' && (
              <Button variant="secondary" onClick={() => setEditing(question)}>
                Revise
              </Button>
            )}
            <ReviewActions
              key={question.revision}
              status={question.status}
              name={`version ${question.version}`}
              busy={review.isPending}
              onDecide={(decision, reason) =>
                review.mutate({ id: question.id, revision: question.revision, decision, reason })
              }
            />
          </div>
          <QuestionView question={question} />
        </>
      )}
    </>
  )
}
