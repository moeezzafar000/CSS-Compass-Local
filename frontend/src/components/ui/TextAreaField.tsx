import { useId, type TextareaHTMLAttributes } from 'react'

interface TextAreaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string
  hint?: string
}

export function TextAreaField({ label, error, hint, id, rows = 5, ...props }: TextAreaFieldProps) {
  const autoId = useId()
  const areaId = id ?? autoId
  const messageId = `${areaId}-message`
  const message = error ?? hint
  return (
    <div className="space-y-1.5">
      <label htmlFor={areaId} className="block text-[15px] font-medium text-ink">
        {label}
      </label>
      <textarea
        id={areaId}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={message ? messageId : undefined}
        className={`w-full rounded-md border bg-surface px-3 text-[15px] text-ink placeholder:text-muted py-2 ${error ? 'border-error' : 'border-edge'}`}
        {...props}
      />
      {message && (
        <p id={messageId} className={`text-[13px] ${error ? 'text-error' : 'text-muted'}`}>
          {message}
        </p>
      )}
    </div>
  )
}
