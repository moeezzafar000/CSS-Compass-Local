import { lazy, Suspense } from 'react'
const AnalyticsPage = lazy(() =>
  import('./AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })),
)
export function AnalyticsRoute() {
  return (
    <Suspense fallback={<p role="status">Loading analytics…</p>}>
      <AnalyticsPage />
    </Suspense>
  )
}
