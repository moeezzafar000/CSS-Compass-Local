import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'

import {
  createSource,
  createSubject,
  createTopic,
  listCatalogueSources,
  renameSource,
  renameSubject,
  renameTopic,
  type SourceKind,
} from '@/api/catalogue'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { TextField } from '@/components/ui/TextField'
import { useSubjects, useTopics } from '@/features/materials/useMaterials'

import { adminErrorMessage } from './errors'

const GROUPS = [
  { value: 'COMPULSORY', label: 'Compulsory' },
  { value: 'OPTIONAL', label: 'Optional' },
]
const KINDS: { value: SourceKind; label: string }[] = [
  { value: 'OFFICIAL_PAPER', label: 'Official paper' },
  { value: 'BOOK', label: 'Book' },
  { value: 'TEAM_AUTHORED', label: 'Team authored' },
  { value: 'NEWS', label: 'News' },
  { value: 'VIDEO', label: 'Video' },
]

/** One record with a rename box. Codes never change (D54). */
function RenameRow({
  label,
  detail,
  onRename,
}: {
  label: string
  detail: string
  onRename: (name: string) => Promise<unknown>
}) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(label)
  const rename = useMutation({
    mutationFn: () => onRename(value.trim()),
    onSuccess: () => setEditing(false),
  })
  if (!editing) {
    return (
      <li className="flex flex-wrap items-center justify-between gap-2 border-b border-line py-2">
        <span>
          <span className="text-ink">{label}</span>{' '}
          <span className="text-[13px] text-muted">{detail}</span>
        </span>
        <Button variant="ghost" onClick={() => setEditing(true)}>
          Rename {label}
        </Button>
      </li>
    )
  }
  return (
    <li className="space-y-2 border-b border-line py-2">
      <TextField
        label={`New name for ${label}`}
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <span className="flex gap-2">
        <Button disabled={!value.trim() || rename.isPending} onClick={() => rename.mutate()}>
          Save name
        </Button>
        <Button variant="secondary" onClick={() => setEditing(false)}>
          Cancel
        </Button>
      </span>
      {rename.isError && <Alert tone="error">{adminErrorMessage(rename.error)}</Alert>}
    </li>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="space-y-4">
      <h2 className="text-xl">{title}</h2>
      {children}
    </Card>
  )
}

function useForm<T extends Record<string, string>>(initial: T) {
  const [values, setValues] = useState(initial)
  const set = (name: keyof T) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [name]: e.target.value }))
  return { values, set, reset: () => setValues(initial) }
}

function Subjects() {
  const subjects = useSubjects()
  const client = useQueryClient()
  const refresh = () => client.invalidateQueries({ queryKey: ['subjects'] })
  const form = useForm({ code: '', name: '', group: 'COMPULSORY', order: '' })
  const add = useMutation({
    mutationFn: () =>
      createSubject({
        code: form.values.code.trim().toUpperCase(),
        name: form.values.name.trim(),
        group: form.values.group as 'COMPULSORY' | 'OPTIONAL',
        display_order: Number(form.values.order),
      }),
    onSuccess: () => {
      form.reset()
      return refresh()
    },
  })
  return (
    <Section title="Subjects">
      <ul aria-label="Subjects">
        {subjects.data?.map((s) => (
          <RenameRow
            key={s.id}
            label={s.name}
            detail={`${s.code} · ${s.group === 'COMPULSORY' ? 'Compulsory' : 'Optional'}`}
            onRename={(name) => renameSubject(s.id, name).then(refresh)}
          />
        ))}
      </ul>
      <AddForm
        title="Add a subject"
        onSubmit={() => add.mutate()}
        ready={!!form.values.code && !!form.values.name.trim() && !!form.values.order}
        busy={add.isPending}
        error={add.error}
      >
        <TextField
          label="Subject code"
          hint="Capital letters, digits and dashes."
          value={form.values.code}
          onChange={form.set('code')}
        />
        <TextField label="Subject name" value={form.values.name} onChange={form.set('name')} />
        <SelectField
          label="Group"
          value={form.values.group}
          options={GROUPS}
          onChange={form.set('group')}
        />
        <TextField
          label="Subject order"
          inputMode="numeric"
          value={form.values.order}
          onChange={form.set('order')}
        />
      </AddForm>
    </Section>
  )
}

function Topics() {
  const subjects = useSubjects()
  const [chosen, setChosen] = useState('')
  const subjectId = chosen || subjects.data?.[0]?.id || ''
  const topics = useTopics(subjectId)
  const client = useQueryClient()
  const refresh = () => client.invalidateQueries({ queryKey: ['topics', subjectId] })
  const form = useForm({ code: '', name: '', order: '', parent: '' })
  const add = useMutation({
    mutationFn: () =>
      createTopic({
        subject_id: subjectId,
        code: form.values.code.trim().toUpperCase(),
        name: form.values.name.trim(),
        display_order: Number(form.values.order),
        parent_id: form.values.parent || null,
      }),
    onSuccess: () => {
      form.reset()
      return refresh()
    },
  })
  const parents = [
    { value: '', label: 'None (a main topic)' },
    ...(topics.data ?? []).filter((t) => !t.parent_id).map((t) => ({ value: t.id, label: t.name })),
  ]
  return (
    <Section title="Topics">
      <div className="max-w-sm">
        <SelectField
          label="Topics of subject"
          value={subjectId}
          options={(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name }))}
          onChange={(e) => setChosen(e.target.value)}
        />
      </div>
      <ul aria-label="Topics">
        {topics.data?.map((t) => (
          <RenameRow
            key={t.id}
            label={t.name}
            detail={t.parent_id ? `${t.code} · sub-topic` : t.code}
            onRename={(name) => renameTopic(t.id, name).then(refresh)}
          />
        ))}
      </ul>
      <AddForm
        title="Add a topic"
        onSubmit={() => add.mutate()}
        ready={
          !!subjectId && !!form.values.code && !!form.values.name.trim() && !!form.values.order
        }
        busy={add.isPending}
        error={add.error}
      >
        <TextField label="Topic code" value={form.values.code} onChange={form.set('code')} />
        <TextField label="Topic name" value={form.values.name} onChange={form.set('name')} />
        <TextField
          label="Topic order"
          inputMode="numeric"
          value={form.values.order}
          onChange={form.set('order')}
        />
        <SelectField
          label="Part of"
          value={form.values.parent}
          options={parents}
          onChange={form.set('parent')}
        />
      </AddForm>
    </Section>
  )
}

function Sources() {
  const sources = useQuery({
    queryKey: ['catalogue-sources'],
    queryFn: ({ signal }) => listCatalogueSources(signal),
  })
  const client = useQueryClient()
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['catalogue-sources'] }),
      client.invalidateQueries({ queryKey: ['admin', 'sources'] }),
    ])
  const form = useForm({
    publisher: '',
    title: '',
    kind: 'TEAM_AUTHORED',
    date: '',
    basis: '',
    url: '',
  })
  const add = useMutation({
    mutationFn: () =>
      createSource({
        publisher: form.values.publisher.trim(),
        title: form.values.title.trim(),
        source_kind: form.values.kind as SourceKind,
        access_date: form.values.date,
        permission_basis: form.values.basis.trim(),
        url: form.values.url.trim() || null,
      }),
    onSuccess: () => {
      form.reset()
      return refresh()
    },
  })
  const v = form.values
  return (
    <Section title="Sources">
      {sources.isError && <Alert tone="error">{adminErrorMessage(sources.error)}</Alert>}
      <ul aria-label="Sources">
        {sources.data?.map((s) => (
          <RenameRow
            key={s.id}
            label={s.title}
            detail={`${s.publisher}${s.access_date ? ` · accessed ${s.access_date}` : ''}`}
            onRename={(title) => renameSource(s.id, title).then(refresh)}
          />
        ))}
      </ul>
      <AddForm
        title="Add a source"
        onSubmit={() => add.mutate()}
        ready={!!v.publisher.trim() && !!v.title.trim() && !!v.date && !!v.basis.trim()}
        busy={add.isPending}
        error={add.error}
      >
        <TextField label="Publisher" value={v.publisher} onChange={form.set('publisher')} />
        <TextField label="Source title" value={v.title} onChange={form.set('title')} />
        <SelectField label="Kind" value={v.kind} options={KINDS} onChange={form.set('kind')} />
        <TextField label="Date accessed" type="date" value={v.date} onChange={form.set('date')} />
        <TextField
          label="Permission basis"
          hint="Why we may use it, for example a public notice."
          value={v.basis}
          onChange={form.set('basis')}
        />
        <TextField label="Link (optional)" value={v.url} onChange={form.set('url')} />
      </AddForm>
    </Section>
  )
}

function AddForm({
  title,
  onSubmit,
  ready,
  busy,
  error,
  children,
}: {
  title: string
  onSubmit: () => void
  ready: boolean
  busy: boolean
  error: unknown
  children: ReactNode
}) {
  return (
    <form
      aria-label={title}
      className="space-y-3 border-t border-line pt-4"
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        onSubmit()
      }}
    >
      <h3 className="text-[15px] font-semibold text-ink">{title}</h3>
      <div className="grid gap-3 sm:grid-cols-2">{children}</div>
      <Button type="submit" disabled={!ready || busy}>
        {busy ? 'Adding…' : title}
      </Button>
      {error ? <Alert tone="error">{adminErrorMessage(error)}</Alert> : null}
    </form>
  )
}

/** M10 FR-053 (D54): add and rename subjects, topics and sources. Codes stay fixed. */
export function CataloguePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        overline="Academic content"
        title="Subjects, topics and sources"
        description="Add the catalogue records that materials and questions point to. Codes cannot change after they are added, and records are never deleted here because other content uses them."
      />
      <Subjects />
      <Topics />
      <Sources />
    </div>
  )
}
