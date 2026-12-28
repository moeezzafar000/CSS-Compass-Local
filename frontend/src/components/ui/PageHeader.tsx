import type { ReactNode } from 'react'

/** Overline, page title and an optional action (for example "New material"). */
export function PageHeader({
  overline,
  title,
  description,
  action,
}: {
  overline?: string
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="space-y-1">
        {overline && <p className="eyebrow">{overline}</p>}
        <h1>{title}</h1>
        {description && <p className="text-lg text-muted">{description}</p>}
      </div>
      {action}
    </div>
  )
}
