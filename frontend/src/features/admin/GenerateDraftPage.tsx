import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { generateQuestionDraft, listQuestionTemplates } from '@/api/admin'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { SelectField } from '@/components/ui/SelectField'

import { adminErrorMessage, adminFieldErrors } from './errors'
import { LoadError } from './LoadError'
import { PickMany, PickOne } from './pickers'
import { useAllTopicNames, useSourceNames } from './useNames'
import { checkId, type Errors } from './validation'

/** M06 FR-034: fill an approved template for one topic. The result is a hidden DRAFT. */
export function GenerateDraftPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const templates = useQuery({
    queryKey: ['admin', 'question-templates'],
    queryFn: ({ signal }) => listQuestionTemplates(signal),
  })
  const [topic, setTopic] = useState('')
  const [sourceIds, setSourceIds] = useState<string[]>([])
  const topics = useAllTopicNames()
  const sources = useSourceNames()
  const [templateId, setTemplateId] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const generate = useMutation({
    mutationFn: generateQuestionDraft,
    onSuccess: async (draft) => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      navigate(`/admin/questions/${draft.id}`, {
        state: { notice: 'Template draft created. Add a rubric before sending it for review.' },
      })
    },
  })

  const chosen = templates.data?.find((t) => t.id === (templateId || templates.data?.[0]?.id))
  const serverErrors = adminFieldErrors(generate.error)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    const next: Errors = {}
    checkId(next, 'topic_id', topic, 'Choose a topic.')
    if (sourceIds.length === 0) next.source_ids = 'Choose at least one source.'
    else if (sourceIds.length > 5) next.source_ids = 'At most 5 sources.'
    setErrors(next)
    if (Object.keys(next).length > 0 || !chosen) return
    generate.mutate({ topic_id: topic, template_id: chosen.id, source_ids: sourceIds })
  }

  return (
    <>
      <h1>Draft from a template</h1>
      <Link
        to="/admin/questions"
        className="text-sm font-medium text-action underline underline-offset-2"
      >
        Back to questions
      </Link>
      <p className="text-sm text-muted">
        Fills fixed wording with a topic and its sources. The draft is labelled template generated,
        stays hidden from students and is a practice prompt, not a prediction of a future paper.
      </p>
      {templates.isError && (
        <LoadError error={templates.error} onRetry={() => templates.refetch()} />
      )}
      {templates.data && (
        <form className="space-y-4" onSubmit={onSubmit} noValidate>
          <SelectField
            label="Template"
            value={chosen?.id ?? ''}
            options={templates.data.map((t) => ({ value: t.id, label: t.label }))}
            onChange={(e) => setTemplateId(e.target.value)}
          />
          {chosen && <p className="text-sm text-muted">Example: {chosen.example}</p>}
          <PickOne
            label="Topic"
            list={topics}
            value={topic}
            placeholder="Choose a topic"
            unknown="Topic not in this list"
            error={errors.topic_id ?? serverErrors.topic_id}
            onChange={setTopic}
          />
          <PickMany
            label="Sources"
            list={sources}
            selected={sourceIds}
            unknown="Source not in this list"
            empty="There are no sources yet."
            hint="One to five."
            error={errors.source_ids ?? serverErrors.source_ids}
            onChange={setSourceIds}
          />
          {generate.isError && <Alert tone="error">{adminErrorMessage(generate.error)}</Alert>}
          <Button type="submit" disabled={generate.isPending}>
            {generate.isPending ? 'Creating…' : 'Create draft'}
          </Button>
        </form>
      )}
    </>
  )
}
