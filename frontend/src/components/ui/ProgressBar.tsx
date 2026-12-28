/** A thin horizontal bar. `value` is 0 to 100; pass null for "no data" (an empty track). */
export function ProgressBar({ value, label }: { value: number | null; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value ?? undefined}
      className="h-2 w-full overflow-hidden rounded-sm bg-[var(--chart-track)]"
    >
      {value !== null && (
        <div
          className="h-full bg-[var(--chart-1)]"
          style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
        />
      )}
    </div>
  )
}
