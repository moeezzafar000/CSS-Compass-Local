import type { DateFilters } from '@/api/analytics'
import { TextField } from '@/components/ui/TextField'

export function DateRangeFields({
  value,
  onChange,
}: {
  value: DateFilters
  onChange: (next: DateFilters) => void
}) {
  return (
    <>
      <TextField
        label="From"
        type="date"
        value={value.from ?? ''}
        onChange={(e) => onChange({ ...value, from: e.target.value })}
      />
      <TextField
        label="To"
        type="date"
        value={value.to ?? ''}
        onChange={(e) => onChange({ ...value, to: e.target.value })}
      />
    </>
  )
}
