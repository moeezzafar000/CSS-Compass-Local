import { useState, type FormEvent } from 'react'

import { QUESTION_TYPES, type QuestionType } from '@/api/admin'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

import { adminErrorMessage, adminFieldErrors } from './errors'
import { choices } from './format'
import { OptionsEditor } from './OptionsEditor'
import { PickMany, PickOne } from './pickers'
import { usesRubric, validateQuestion, type QuestionValues } from './questionValues'
import { useRubricNames, useSourceNames, useSubjectNames, useTopicNames } from './useNames'
import { WORD_CAPS, parseList, type Errors } from './validation'

export function QuestionForm({
  initial,
  typeLocked = false,
  submitText,
  saving,
  saveError,
  onSubmit,
}: {
  initial: QuestionValues
  typeLocked?: boolean
  submitText: string
  saving: boolean
  saveError: unknown
  /** Returns a message when there is nothing to send. */
  onSubmit: (values: QuestionValues) => string | void
}) {
  const [values, setValues] = useState(initial)
  const [clientErrors, setClientErrors] = useState<Errors>({})
  const [notice, setNotice] = useState<string | null>(null)
  const errors: Errors = { ...adminFieldErrors(saveError), ...clientErrors }
  const message = notice ?? (saveError ? adminErrorMessage(saveError) : null)
  const subjects = useSubjectNames()
  const topics = useTopicNames(values.subject_id)
  const sources = useSourceNames()
  const rubrics = useRubricNames(usesRubric(values.type) ? values.subject_id : '', values.type)

  const bind = (name: Exclude<keyof QuestionValues, 'options' | 'type'>, errorKey = name) => ({
    value: values[name],
    error: errors[errorKey],
    onChange: (event: { target: { value: string } }) =>
      setValues((current) => ({ ...current, [name]: event.target.value })),
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    const found = validateQuestion(values, initial)
    setClientErrors(found)
    setNotice(null)
    if (Object.keys(found).length === 0) setNotice(onSubmit(values) ?? null)
  }

  const cap = WORD_CAPS[values.type]
  return (
    <form className="space-y-4" onSubmit={submit} noValidate>
      {message && <Alert tone="error">{message}</Alert>}
      <SelectField
        label="Type"
        options={choices(QUESTION_TYPES)}
        value={values.type}
        disabled={typeLocked}
        // A rubric belongs to one question type.
        onChange={(e) =>
          setValues((v) => ({ ...v, type: e.target.value as QuestionType, rubric_version_id: '' }))
        }
      />
      <TextAreaField label="Question" {...bind('prompt')} />
      <PickOne
        label="Subject"
        list={subjects}
        value={values.subject_id}
        placeholder="Choose a subject"
        unknown="Subject not in this list"
        error={errors.subject_id}
        // Topics and rubrics belong to one subject.
        onChange={(subject_id) =>
          setValues((v) => ({ ...v, subject_id, topic_ids: '', rubric_version_id: '' }))
        }
      />
      <PickMany
        label="Topics"
        list={topics}
        selected={parseList(values.topic_ids)}
        unknown="Topic not in this subject"
        empty={values.subject_id ? 'This subject has no topics.' : 'Choose a subject first.'}
        error={errors.topic_ids}
        onChange={(ids) => setValues((v) => ({ ...v, topic_ids: ids.join(', ') }))}
      />
      <PickOne
        label="Source"
        list={sources}
        value={values.source_id}
        placeholder="Choose a source"
        unknown="Source not in this list"
        error={errors.source_id}
        onChange={(source_id) => setValues((v) => ({ ...v, source_id }))}
      />
      <TextField label="Maximum mark" inputMode="decimal" {...bind('max_mark')} />
      <fieldset className="space-y-4 rounded-lg border border-line p-4">
        <legend className="px-1 text-sm font-medium text-ink">Past paper (optional)</legend>
        <p className="text-sm text-muted">
          Fill both only for a question taken from an examination paper. They count it in the topic
          history, and the year is kept on every later version.
        </p>
        <TextField label="Examination year" inputMode="numeric" {...bind('paper_year')} />
        <TextField label="Question number in the paper" inputMode="numeric" {...bind('paper_no')} />
      </fieldset>
      {values.type === 'MCQ' ? (
        <>
          <OptionsEditor
            options={values.options}
            correct={values.correct}
            error={errors.options}
            keyError={errors.key}
            onChange={(options, correct) => setValues((v) => ({ ...v, options, correct }))}
          />
          <TextAreaField
            label="Explanation (optional)"
            hint="Why the correct option is right. A student sees it only after the attempt is submitted and marked, never while answering. Leave blank to show none."
            rows={3}
            {...bind('explanation')}
          />
        </>
      ) : (
        <TextField
          label={cap ? `Word limit (at most ${cap})` : 'Word limit (optional)'}
          inputMode="numeric"
          {...bind('word_limit')}
        />
      )}
      {values.type === 'SHORT' && (
        <TextAreaField
          label="Accepted answers"
          hint="One per line, up to 10."
          {...bind('accepted_answers', 'key' as 'accepted_answers')}
        />
      )}
      {values.type === 'SHORT' && (
        <TextField
          label="Numeric tolerance (optional)"
          hint="Only for a number answer. An answer within this distance of an accepted number gets full marks, so 0.01 accepts 3.14 for 3.1416. Leave blank to compare numbers exactly."
          inputMode="decimal"
          {...bind('tolerance')}
        />
      )}
      {usesRubric(values.type) && (
        <>
          <PickOne
            label="Rubric"
            list={rubrics}
            value={values.rubric_version_id}
            placeholder={values.subject_id ? 'Choose a rubric' : 'Choose a subject first'}
            unknown="Rubric not in this list"
            error={errors.rubric_version_id}
            hint={
              values.subject_id && rubrics.ready && rubrics.choices.length === 0
                ? 'No rubric of this type for this subject yet. Add one under Rubrics.'
                : undefined
            }
            onChange={(rubric_version_id) => setValues((v) => ({ ...v, rubric_version_id }))}
          />
          <TextAreaField
            label="Model answer (optional)"
            {...bind('model_answer', 'key' as 'model_answer')}
          />
        </>
      )}
      <Button type="submit" disabled={saving}>
        {saving ? 'Saving…' : submitText}
      </Button>
    </form>
  )
}
