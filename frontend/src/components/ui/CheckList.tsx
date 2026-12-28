import { useId } from 'react'

export interface Choice {
  value: string
  label: string
}

interface CheckListProps {
  label: string
  choices: readonly Choice[]
  selected: readonly string[]
  onChange: (selected: string[]) => void
  /** Shown for a selected value that no choice names, so it can be seen and unticked. */
  unknown?: string
  /** Shown when there is nothing to tick. */
  empty?: string
  error?: string
  hint?: string
}

/** Tick several named items. A long list scrolls inside its box. */
export function CheckList({
  label,
  choices,
  selected,
  onChange,
  unknown = 'Item not in this list',
  empty = 'Nothing to choose yet.',
  error,
  hint,
}: CheckListProps) {
  const messageId = useId()
  const message = error ?? hint
  const missing = selected.filter((value) => !choices.some((c) => c.value === value))
  const rows = [
    ...choices,
    ...missing.map((value, i) => ({
      value,
      label: missing.length > 1 ? `${unknown} (${i + 1})` : unknown,
    })),
  ]
  return (
    <fieldset className="space-y-1.5" aria-describedby={message ? messageId : undefined}>
      <legend className="mb-1.5 text-[15px] font-medium text-ink">{label}</legend>
      <div
        className={`max-h-56 overflow-y-auto rounded-md border bg-surface px-3 py-1 ${error ? 'border-error' : 'border-edge'}`}
      >
        {rows.length === 0 && <p className="py-1 text-[15px] text-muted">{empty}</p>}
        {rows.map((row) => (
          <label key={row.value} className="flex items-start gap-2.5 py-1.5 text-[15px] text-ink">
            <input
              type="checkbox"
              className="mt-1 size-4 shrink-0"
              checked={selected.includes(row.value)}
              onChange={(e) =>
                onChange(
                  e.target.checked
                    ? [...selected, row.value]
                    : selected.filter((value) => value !== row.value),
                )
              }
            />
            <span className="min-w-0 break-words">{row.label}</span>
          </label>
        ))}
      </div>
      {message && (
        <p id={messageId} className={`text-[13px] ${error ? 'text-error' : 'text-muted'}`}>
          {message}
        </p>
      )}
    </fieldset>
  )
}
