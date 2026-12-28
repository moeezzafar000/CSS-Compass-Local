import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'

import { createRubric } from '@/api/admin'
import { getSubjects } from '@/api/materials'

import { LoadError } from './LoadError'
import { RubricForm } from './RubricForm'
import { initialRubric, toNewRubric } from './rubricValues'

export function NewRubricPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const subjects = useQuery({
    queryKey: ['subjects'],
    queryFn: ({ signal }) => getSubjects(signal),
  })
  const create = useMutation({
    mutationFn: createRubric,
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      navigate(`/admin/rubrics/${created.id}`, { state: { notice: 'Draft rubric created.' } })
    },
  })
  return (
    <>
      <h1>New rubric</h1>
      <Link
        to="/admin/rubrics"
        className="text-sm font-medium text-action underline underline-offset-2"
      >
        Back to rubrics
      </Link>
      {subjects.isPending && <p role="status">Loading…</p>}
      {subjects.isError && <LoadError error={subjects.error} onRetry={() => subjects.refetch()} />}
      {subjects.data && (
        <RubricForm
          initial={initialRubric()}
          subjects={subjects.data}
          submitText="Save draft"
          saving={create.isPending}
          saveError={create.error}
          onSubmit={(values) => create.mutate(toNewRubric(values))}
        />
      )}
    </>
  )
}
