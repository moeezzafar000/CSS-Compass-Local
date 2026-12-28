import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { OPTIONS_MAX, OPTIONS_MIN, type OptionValue } from './questionValues'

const LETTERS = 'ABCDEFGHIJ'

export function OptionsEditor({
  options,
  correct,
  error,
  keyError,
  onChange,
}: {
  options: OptionValue[]
  correct: string
  error?: string
  keyError?: string
  onChange: (options: OptionValue[], correct: string) => void
}) {
  function edit(index: number, text: string) {
    onChange(
      options.map((o, i) => (i === index ? { ...o, text } : o)),
      correct,
    )
  }

  function add() {
    const id = [...LETTERS].find((letter) => !options.some((o) => o.id === letter))!
    onChange([...options, { id, text: '' }], correct)
  }

  function remove(index: number) {
    const removed = options[index].id
    onChange(
      options.filter((_, i) => i !== index),
      correct === removed ? '' : correct,
    )
  }

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-ink">Options (select the correct one)</legend>
      {options.map((option, index) => (
        <div key={option.id} className="flex items-end gap-2">
          <input
            type="radio"
            name="correct"
            aria-label={`Option ${option.id} is correct`}
            checked={correct === option.id}
            onChange={() => onChange(options, option.id)}
            className="mb-3"
          />
          <div className="flex-1">
            <TextField
              label={`Option ${option.id}`}
              value={option.text}
              onChange={(e) => edit(index, e.target.value)}
            />
          </div>
          <Button
            type="button"
            variant="secondary"
            aria-label={`Remove option ${option.id}`}
            disabled={options.length <= OPTIONS_MIN}
            onClick={() => remove(index)}
          >
            Remove
          </Button>
        </div>
      ))}
      {[error, keyError].filter(Boolean).map((message) => (
        <p key={message} role="alert" className="text-sm text-error">
          {message}
        </p>
      ))}
      <Button
        type="button"
        variant="secondary"
        disabled={options.length >= OPTIONS_MAX}
        onClick={add}
      >
        Add option
      </Button>
    </fieldset>
  )
}
