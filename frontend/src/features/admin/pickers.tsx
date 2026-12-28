import { CheckList } from '@/components/ui/CheckList'
import { SelectField } from '@/components/ui/SelectField'

import { LoadError } from './LoadError'
import type { Names } from './useNames'

interface PickerProps {
  label: string
  list: Names
  unknown: string
  error?: string
  hint?: string
}

/** One named item. A saved value the list does not have stays selected and is said to be so. */
export function PickOne({
  label,
  list,
  value,
  onChange,
  unknown,
  placeholder,
  error,
  hint,
}: PickerProps & { value: string; onChange: (value: string) => void; placeholder: string }) {
  const known = value === '' || list.choices.some((c) => c.value === value)
  return (
    <div className="space-y-2">
      <SelectField
        label={label}
        value={value}
        error={error}
        hint={hint}
        options={[
          { value: '', label: placeholder },
          ...list.choices,
          ...(known ? [] : [{ value, label: list.ready ? unknown : 'Loading…' }]),
        ]}
        onChange={(e) => onChange(e.target.value)}
      />
      {Boolean(list.error) && <LoadError error={list.error} onRetry={list.retry} />}
    </div>
  )
}

/** Several named items. */
export function PickMany({
  label,
  list,
  selected,
  onChange,
  unknown,
  empty,
  error,
  hint,
}: PickerProps & {
  selected: string[]
  onChange: (selected: string[]) => void
  empty: string
}) {
  return (
    <div className="space-y-2">
      <CheckList
        label={label}
        choices={list.choices}
        selected={list.ready ? selected : []}
        onChange={onChange}
        unknown={unknown}
        empty={list.ready || list.error ? empty : 'Loading…'}
        error={error}
        hint={hint}
      />
      {Boolean(list.error) && <LoadError error={list.error} onRetry={list.retry} />}
    </div>
  )
}
