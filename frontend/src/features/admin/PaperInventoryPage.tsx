import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import {
  deletePaperRecord,
  listPaperRecords,
  savePaperRecord,
  type PaperRecord,
  type PaperStatus,
} from '@/api/trends'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { TextField } from '@/components/ui/TextField'
import { useSubjects } from '@/features/materials/useMaterials'

import { adminErrorMessage } from './errors'
import { LoadError } from './LoadError'

const STATUSES = [
  { value: 'RECORDED', label: 'Paper held' },
  { value: 'UNAVAILABLE', label: 'Paper not available' },
]

function describe(record: PaperRecord): string {
  if (record.status === 'UNAVAILABLE') return `Not available: ${record.reason ?? ''}`
  return record.expected_questions === null
    ? 'Held, question count not recorded'
    : `Held, ${record.expected_questions} questions in the paper`
}

/** M06 FR-031 (D53): record each paper's real question count, or why a paper is missing. */
export function PaperInventoryPage() {
  const subjects = useSubjects()
  const [chosen, setChosen] = useState('')
  const subjectId = chosen || subjects.data?.[0]?.id || ''
  const [year, setYear] = useState('')
  const [status, setStatus] = useState<PaperStatus>('RECORDED')
  const [expected, setExpected] = useState('')
  const [reason, setReason] = useState('')
  const client = useQueryClient()
  const key = ['paper-inventory', subjectId]
  const records = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => listPaperRecords(subjectId, signal),
    enabled: subjectId !== '',
  })
  const refresh = () => client.invalidateQueries({ queryKey: key })
  const save = useMutation({
    mutationFn: () =>
      savePaperRecord(subjectId, Number(year), {
        status,
        expected_questions: status === 'RECORDED' && expected ? Number(expected) : null,
        reason: reason.trim() || null,
      }),
    onSuccess: () => {
      setYear('')
      setExpected('')
      setReason('')
      return refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (paperYear: number) => deletePaperRecord(subjectId, paperYear),
    onSuccess: refresh,
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }

  function edit(record: PaperRecord) {
    setYear(String(record.year))
    setStatus(record.status)
    setExpected(record.expected_questions === null ? '' : String(record.expected_questions))
    setReason(record.reason ?? '')
  }

  const subjectOptions = (subjects.data ?? []).map((s) => ({ value: s.id, label: s.name }))
  const needsReason = status === 'UNAVAILABLE' && reason.trim() === ''

  return (
    <div className="space-y-6">
      <PageHeader
        overline="Academic content"
        title="Past-paper inventory"
        description="Record how many questions each real paper had, or that a paper could not be obtained. The topic trends page shows this to students."
      />
      {subjects.isError && (
        <LoadError error={subjects.error} onRetry={() => void subjects.refetch()} />
      )}
      <div className="max-w-sm">
        <SelectField
          label="Subject"
          value={subjectId}
          options={subjectOptions}
          onChange={(e) => setChosen(e.target.value)}
        />
      </div>
      <Card className="space-y-4">
        <h2 className="text-xl">Add or change a paper</h2>
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={onSubmit}>
          <TextField
            label="Year"
            inputMode="numeric"
            value={year}
            onChange={(e) => setYear(e.target.value)}
            required
          />
          <SelectField
            label="Status"
            value={status}
            options={STATUSES}
            onChange={(e) => setStatus(e.target.value as PaperStatus)}
          />
          {status === 'RECORDED' ? (
            <TextField
              label="Questions in the real paper"
              hint="Leave empty if not known."
              inputMode="numeric"
              value={expected}
              onChange={(e) => setExpected(e.target.value)}
            />
          ) : (
            <TextField
              label="Reason"
              hint="Required: why the paper is not available."
              value={reason}
              maxLength={300}
              onChange={(e) => setReason(e.target.value)}
            />
          )}
          <div className="flex items-end">
            <Button type="submit" disabled={!subjectId || !year || needsReason || save.isPending}>
              {save.isPending ? 'Saving…' : 'Save paper'}
            </Button>
          </div>
        </form>
        {save.isError && <Alert tone="error">{adminErrorMessage(save.error)}</Alert>}
      </Card>
      {records.isError && (
        <LoadError error={records.error} onRetry={() => void records.refetch()} />
      )}
      {remove.isError && <Alert tone="error">{adminErrorMessage(remove.error)}</Alert>}
      {records.data && records.data.length === 0 && (
        <p className="text-[15px] text-muted">No papers recorded for this subject yet.</p>
      )}
      <ul aria-label="Recorded papers" className="space-y-2">
        {records.data?.map((record) => (
          <li key={record.year}>
            <Card className="flex flex-wrap items-center justify-between gap-3 !p-4">
              <p>
                <span className="font-semibold text-ink">{record.year}</span>{' '}
                <span className="text-muted">{describe(record)}</span>
              </p>
              <span className="flex gap-2">
                <Button variant="secondary" onClick={() => edit(record)}>
                  Edit {record.year}
                </Button>
                <Button
                  variant="ghost"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(record.year)}
                >
                  Remove {record.year}
                </Button>
              </span>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  )
}
