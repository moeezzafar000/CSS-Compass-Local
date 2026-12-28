import { useId, useState, type InputHTMLAttributes } from 'react'

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  hint?: string
}

/** Labelled input with an error line wired up through aria-describedby. */
export function TextField({ label, error, hint, id, className = '', ...props }: TextFieldProps) {
  const [visible, setVisible] = useState(false)
  const [caps, setCaps] = useState(false)
  const secret = props.type === 'password'
  const autoId = useId()
  const inputId = id ?? autoId
  const messageId = `${inputId}-message`
  const message = error ?? hint
  return (
    <div className="space-y-1.5">
      <label htmlFor={inputId} className="block text-[15px] font-medium text-ink">
        {label}
      </label>
      <div className="relative">
        <input
          id={inputId}
          aria-invalid={error ? true : undefined}
          aria-describedby={message ? messageId : undefined}
          className={`h-10 w-full rounded-md border bg-surface px-3 text-[15px] text-ink placeholder:text-muted ${error ? 'border-error' : 'border-edge'} ${className}`}
          {...props}
          type={secret && visible ? 'text' : props.type}
          style={secret ? { paddingRight: '5rem' } : props.style}
          onKeyUp={(e) => {
            if (secret) setCaps(e.getModifierState('CapsLock'))
            props.onKeyUp?.(e)
          }}
        />
        {secret && (
          <button
            className="absolute inset-y-0 right-0 px-4 text-sm font-medium text-action"
            type="button"
            aria-pressed={visible}
            aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()}
            onClick={() => setVisible(!visible)}
          >
            {visible ? 'Hide' : 'Show'}
          </button>
        )}
      </div>
      {secret && caps && (
        <p role="status" className="text-warning">
          Caps Lock is on
        </p>
      )}
      {message && (
        <p id={messageId} className={`text-[13px] ${error ? 'text-error' : 'text-muted'}`}>
          {message}
        </p>
      )}
    </div>
  )
}
