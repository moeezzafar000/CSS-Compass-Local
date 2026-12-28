import { useState, type FormEvent } from 'react'

import { RUBRIC_TYPES, type RubricType } from '@/api/admin'
import type { Subject } from '@/api/materials'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

import { ConceptsEditor } from './ConceptsEditor'
import { CriteriaEditor } from './CriteriaEditor'
import { adminErrorMessage, adminFieldErrors } from './errors'
import { PickMany } from './pickers'
import { choices } from './format'
import { changeType, isSemantic, validateRubric, type RubricValues } from './rubricValues'
import { useResourceNames, useSourceNames } from './useNames'
import { parseList, type Errors } from './validation'

export function RubricForm({
  initial,
  subjects,
  typeLocked = false,
  submitText,
  saving,
  saveError,
  onSubmit,
}: {
  initial: RubricValues
  subjects: Pick<Subject, 'id' | 'code' | 'name'>[]
  typeLocked?: boolean
  submitText: string
  saving: boolean
  saveError: unknown
  /** Returns a message when there is nothing to send. */
  onSubmit: (values: RubricValues) => string | void
}) {
  const [values, setValues] = useState(initial)
  const [clientErrors, setClientErrors] = useState<Errors>({})
  const [notice, setNotice] = useState<string | null>(null)
  const server = adminFieldErrors(saveError)
  const errors: Errors = {
    ...server,
    ...(server.human_criteria ? { criteria: server.human_criteria } : {}),
    ...clientErrors,
  }
  const message = notice ?? (saveError ? adminErrorMessage(saveError) : null)
  const semantic = isSemantic(values.question_type)
  const sources = useSourceNames()
  const resources = useResourceNames(semantic ? values.subject_id : '')

  function submit(event: FormEvent) {
    event.preventDefault()
    const code = subjects.find((s) => s.id === values.subject_id)?.code
    const found = validateRubric(values, code)
    setClientErrors(found)
    setNotice(null)
    if (Object.keys(found).length === 0) setNotice(onSubmit(values) ?? null)
  }

  return (
    <form
      className="space-y-5 rounded-lg border border-line bg-surface p-6"
      onSubmit={submit}
      noValidate
    >
      {message && <Alert tone="error">{message}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Rubric name"
          value={values.title}
          error={errors.title}
          onChange={(e) => setValues((v) => ({ ...v, title: e.target.value }))}
        />
        <SelectField
          label="Question type"
          options={choices(RUBRIC_TYPES)}
          value={values.question_type}
          disabled={typeLocked}
          onChange={(e) => setValues((v) => changeType(v, e.target.value as RubricType))}
        />
      </div>
      <p className="text-[13px] text-muted">
        {semantic
          ? 'Marked by the concept checker (Pakistan Affairs and Current Affairs only). It gives feedback, not an exam mark.'
          : 'Essay and précis are always marked by a human reviewer.'}
      </p>
      <SelectField
        label="Subject"
        options={[
          { value: '', label: 'Choose a subject' },
          ...subjects.map((s) => ({ value: s.id, label: `${s.name} (${s.code})` })),
        ]}
        value={values.subject_id}
        aria-invalid={errors.subject_id ? true : undefined}
        onChange={(e) => setValues((v) => ({ ...v, subject_id: e.target.value }))}
      />
      {errors.subject_id && <p className="text-[13px] text-error">{errors.subject_id}</p>}
      <PickMany
        label="Sources"
        list={sources}
        selected={parseList(values.source_refs)}
        unknown="Source not in this list"
        empty="There are no sources yet."
        hint="Where the expected points come from. 1 to 10."
        error={errors.source_refs}
        onChange={(ids) => setValues((v) => ({ ...v, source_refs: ids.join(', ') }))}
      />
      {semantic && (
        <>
          <TextAreaField
            label="Model answer"
            rows={6}
            value={values.model_answer}
            error={errors.model_answer}
            onChange={(e) => setValues((v) => ({ ...v, model_answer: e.target.value }))}
          />
          <ConceptsEditor
            values={values}
            resources={resources}
            errors={errors}
            onChange={(concepts) => setValues((v) => ({ ...v, concepts }))}
          />
        </>
      )}
      <CriteriaEditor
        values={values}
        errors={errors}
        onChange={(criteria) => setValues((v) => ({ ...v, criteria }))}
      />
      <div className="flex justify-end border-t border-line pt-5">
        <Button type="submit" disabled={saving}>
          {saving ? 'Saving…' : submitText}
        </Button>
      </div>
    </form>
  )
}
