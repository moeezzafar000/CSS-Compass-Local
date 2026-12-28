/** "PENDING_REVIEW" -> "Pending review". */
export function label(value: string): string {
  const words = value.replaceAll('_', ' ').toLowerCase()
  return value === 'MCQ' ? value : words.charAt(0).toUpperCase() + words.slice(1)
}

export function choices(values: readonly string[], all?: string) {
  const options = values.map((value) => ({ value, label: label(value) }))
  return all ? [{ value: '', label: all }, ...options] : options
}
