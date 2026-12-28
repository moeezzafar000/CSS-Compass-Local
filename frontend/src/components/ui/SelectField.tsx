import { useId, type SelectHTMLAttributes } from 'react'

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  options: readonly { value: string; label: string }[]
  error?: string
  hint?: string
}

/** Labelled list with an error or hint line wired up through aria-describedby. */
export function SelectField({ label, options, error, hint, id, ...props }: SelectFieldProps) {
  const autoId = useId()
  const selectId = id ?? autoId
  const messageId = `${selectId}-message`
  const message = error ?? hint
  return (
    <div className="space-y-1.5">
      <label htmlFor={selectId} className="block text-[15px] font-medium text-ink">
        {label}
      </label>
      <select
        id={selectId}
        aria-invalid={error ? true : undefined}
        aria-describedby={message ? messageId : undefined}
        className={`h-10 w-full rounded-md border bg-surface px-3 text-[15px] text-ink placeholder:text-muted ${error ? 'border-error' : 'border-edge'}`}
        {...props}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {message && (
        <p id={messageId} className={`text-[13px] ${error ? 'text-error' : 'text-muted'}`}>
          {message}
        </p>
      )}
    </div>
  )
}
