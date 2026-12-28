import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import {
  RESOURCE_TYPES,
  createMaterial,
  getMaterial,
  updateMaterial,
  type MaterialDetail,
} from '@/api/admin'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

import { adminErrorMessage, adminFieldErrors, isConflict } from './errors'
import { choices, label } from './format'
import { LoadError } from './LoadError'
import { initialValues, toCreate, toUpdate, validateMaterial } from './materialValues'
import { ChaptersEditor } from './ChaptersEditor'
import { PdfUpload } from './PdfUpload'
import { PickMany, PickOne } from './pickers'
import { useSourceNames, useSubjectNames, useTopicNames } from './useNames'
import { parseList, type Errors } from './validation'

const BACK = (
  <Link
    to="/admin/materials"
    className="text-sm font-medium text-action underline underline-offset-2"
  >
    Back to materials
  </Link>
)

export function NewMaterialPage() {
  return <MaterialForm />
}

export function EditMaterialPage() {
  const { id = '' } = useParams()
  // A new attempt remounts the form on freshly loaded values.
  const [attempt, setAttempt] = useState(0)
  const material = useQuery({
    queryKey: ['admin', 'material', id],
    queryFn: ({ signal }) => getMaterial(id, signal),
    // Never start editing from an old cached copy.
    gcTime: 0,
  })

  async function reload() {
    await material.refetch()
    setAttempt((n) => n + 1)
  }

  const editable = material.data?.status === 'DRAFT' || material.data?.status === 'REJECTED'
  if (material.data && editable)
    return <MaterialForm key={`${id}-${attempt}`} material={material.data} onReload={reload} />
  return (
    <>
      {BACK}
      {material.isPending && <p role="status">Loading…</p>}
      {material.isError && <LoadError error={material.error} onRetry={() => material.refetch()} />}
      {material.data && (
        <>
          <h1>{material.data.title}</h1>
          <Alert>
            This material is {label(material.data.status).toLowerCase()}. Only draft or rejected
            materials can be edited.
          </Alert>
          {material.data.body_markdown && (
            <p className="whitespace-pre-wrap">{material.data.body_markdown}</p>
          )}
        </>
      )}
    </>
  )
}

function MaterialForm({
  material,
  onReload,
}: {
  material?: MaterialDetail
  onReload?: () => void
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  // The copy this edit started from. A background refetch must not move the revision we send.
  const [saved] = useState(material)
  const [values, setValues] = useState(() => initialValues(saved))
  const [conflict, setConflict] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const editing = saved !== undefined
  const video = values.type === 'VIDEO'
  const subjects = useSubjectNames()
  const topics = useTopicNames(values.subject_id)
  const sources = useSourceNames()

  const save = useMutation({
    mutationFn: async () => {
      if (!saved) return createMaterial(toCreate(values))
      return updateMaterial(saved.id, toUpdate(values, saved)!)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
      const notice = editing ? 'Material saved as a draft.' : 'Draft material created.'
      navigate('/admin/materials', { state: { notice } })
    },
    onError: (error) => {
      setErrors(adminFieldErrors(error))
      setFormError(adminErrorMessage(error))
      setConflict(isConflict(error))
    },
  })

  const bind = (name: Exclude<keyof typeof values, 'chapters'>) => ({
    value: values[name],
    error: errors[name],
    onChange: (event: { target: { value: string } }) =>
      setValues((current) => ({ ...current, [name]: event.target.value })),
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    const found = validateMaterial(values, saved?.has_file)
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length > 0) return
    if (saved && !toUpdate(values, saved)) return setFormError('Nothing has changed.')
    save.mutate()
  }

  return (
    <>
      <h1>{editing ? 'Edit material' : 'New material'}</h1>
      {BACK}
      {formError && <Alert tone="error">{formError}</Alert>}
      {conflict && (
        <Button variant="secondary" onClick={onReload}>
          Discard my changes and reload
        </Button>
      )}
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        <SelectField
          label="Type"
          options={choices(RESOURCE_TYPES)}
          value={values.type}
          disabled={editing}
          onChange={(e) => setValues((v) => ({ ...v, type: e.target.value as typeof values.type }))}
        />
        <TextField label="Title" {...bind('title')} />
        <PickOne
          label="Subject"
          list={subjects}
          value={values.subject_id}
          placeholder="Choose a subject"
          unknown="Subject not in this list"
          error={errors.subject_id}
          // Topics belong to one subject.
          onChange={(subject_id) => setValues((v) => ({ ...v, subject_id, topic_ids: '' }))}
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
        <TextField
          label="Author (optional)"
          hint={
            values.type === 'BOOK'
              ? 'The book page shows "not recorded" when this is blank.'
              : 'Who wrote it, if known.'
          }
          {...bind('author')}
        />
        {values.type === 'BOOK' && (
          <ChaptersEditor
            chapters={values.chapters}
            error={errors.chapters}
            onChange={(chapters) => setValues((v) => ({ ...v, chapters }))}
          />
        )}
        <TextField
          label={values.type === 'PAPER' ? 'Year (required for a past paper)' : 'Year (optional)'}
          inputMode="numeric"
          {...bind('year')}
        />
        {video ? (
          <TextField label="Video URL" type="url" {...bind('video_url')} />
        ) : (
          <>
            {saved?.has_file && (
              <p className="text-sm text-muted">
                A PDF is attached. Choose a file only if you want to replace it.
              </p>
            )}
            <PdfUpload
              error={errors.file_key}
              onBusy={setUploading}
              onUploaded={(file_key) => setValues((v) => ({ ...v, file_key }))}
            />
            <TextAreaField label="Body (Markdown)" rows={10} {...bind('body_markdown')} />
          </>
        )}
        <TextField
          label={values.type === 'ARTICLE' ? 'Article URL' : 'Canonical URL (optional)'}
          type="url"
          {...bind('canonical_url')}
        />
        <Button type="submit" disabled={save.isPending || uploading}>
          {save.isPending ? 'Saving…' : editing ? 'Save changes' : 'Create draft'}
        </Button>
      </form>
    </>
  )
}
