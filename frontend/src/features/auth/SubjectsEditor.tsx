import { useState, type KeyboardEvent } from 'react'

import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { validateSubject } from './validation'

interface SubjectsEditorProps {
  subjects: string[]
  onChange: (subjects: string[]) => void
}

/** The optional_subjects list: add one at a time, remove any. Saved with the profile form. */
export function SubjectsEditor({ subjects, onChange }: SubjectsEditorProps) {
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string>()

  function add() {
    const found = validateSubject(draft, subjects)
    setError(found)
    if (found) return
    onChange([...subjects, draft.trim()])
    setDraft('')
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== 'Enter') return
    // Enter adds the subject instead of saving the whole profile.
    event.preventDefault()
    add()
  }

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-ink">Optional subjects</legend>
      {subjects.length === 0 ? (
        <p className="text-sm text-muted">No optional subjects added yet.</p>
      ) : (
        <ul className="space-y-2">
          {subjects.map((subject) => (
            <li
              key={subject}
              className="flex items-center justify-between rounded-md border border-line bg-surface px-3 py-2 text-sm"
            >
              <span>{subject}</span>
              <button
                type="button"
                className="font-medium text-muted underline"
                aria-label={`Remove ${subject}`}
                onClick={() => onChange(subjects.filter((item) => item !== subject))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-start gap-2">
        <div className="flex-1">
          <TextField
            label="Add a subject"
            value={draft}
            onChange={(e) => {
              setDraft(e.target.value)
              setError(undefined)
            }}
            onKeyDown={onKeyDown}
            error={error}
          />
        </div>
        <Button type="button" variant="secondary" className="mt-6.5" onClick={add}>
          Add
        </Button>
      </div>
    </fieldset>
  )
}
