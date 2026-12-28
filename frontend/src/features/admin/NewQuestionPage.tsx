import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'

import { createQuestion } from '@/api/admin'

import { QuestionForm } from './QuestionForm'
import { initialQuestion, toNewQuestion } from './questionValues'

export function NewQuestionPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const create = useMutation({
    mutationFn: createQuestion,
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      navigate(`/admin/questions/${created.id}`, { state: { notice: 'Draft question created.' } })
    },
  })
  return (
    <>
      <h1>New question</h1>
      <Link
        to="/admin/questions"
        className="text-sm font-medium text-action underline underline-offset-2"
      >
        Back to questions
      </Link>
      <QuestionForm
        initial={initialQuestion()}
        submitText="Create draft"
        saving={create.isPending}
        saveError={create.error}
        onSubmit={(values) => create.mutate(toNewQuestion(values))}
      />
    </>
  )
}
