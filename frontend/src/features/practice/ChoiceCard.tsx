import type { ReactNode } from 'react'

/** A bordered radio option, as on the practice setup screen. */
export function ChoiceCard({
  name,
  value,
  checked,
  onChange,
  title,
  children,
  disabled,
}: {
  name: string
  value: string
  checked: boolean
  onChange: () => void
  title: string
  children?: ReactNode
  disabled?: boolean
}) {
  return (
    <label
      className={`flex cursor-pointer items-start gap-3 rounded-md border p-3 ${
        checked ? 'border-action bg-sage' : 'border-line bg-surface'
      } ${disabled ? 'cursor-not-allowed opacity-60' : ''}`}
    >
      <input
        type="radio"
        name={name}
        value={value}
        checked={checked}
        onChange={onChange}
        disabled={disabled}
        className="mt-1"
      />
      <span>
        <span className="block text-[15px] font-medium text-heading">{title}</span>
        {children && <span className="block text-[13px] text-muted">{children}</span>}
      </span>
    </label>
  )
}
