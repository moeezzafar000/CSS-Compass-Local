import { useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { CONTENT_STATUSES } from '@/api/admin'
import type { AdminAnalytics, DateFilters } from '@/api/analytics'
import { ChartCard } from '@/features/progress/ChartCard'
import { DateRangeFields } from '@/features/progress/DateRangeFields'
import { Failed, Loading } from '@/features/progress/LoadStates'
import { AXIS_TICK } from '@/features/progress/topicBarData'
import { useAdminAnalytics } from '@/features/progress/useAnalytics'

import { label } from './format'

function Tile({ title, value }: { title: string; value: number }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <dt className="text-sm text-muted">{title}</dt>
      <dd className="font-display text-4xl text-heading">{value}</dd>
    </div>
  )
}

function Results({ data }: { data: AdminAnalytics }) {
  const statuses = CONTENT_STATUSES.map((status) => ({
    name: label(status),
    count: data.content_by_status[status],
  }))
  const materials = statuses.reduce((sum, status) => sum + status.count, 0)
  return (
    <>
      <dl className="grid gap-3 sm:grid-cols-3">
        <Tile title="Active users" value={data.active_users} />
        <Tile title="Attempts started" value={data.attempts_started} />
        <Tile title="Attempts submitted" value={data.attempts_submitted} />
        <Tile title="Failed evaluations" value={data.evaluations_failed} />
        <Tile title="Resources opened" value={data.resource_opens.OPENED} />
        <Tile title="Resources downloaded" value={data.resource_opens.DOWNLOADED} />
      </dl>
      <ChartCard title={`Materials by status: count today (${materials} materials)`}>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={statuses}>
              <XAxis dataKey="name" tick={AXIS_TICK} stroke="var(--border-functional)" />
              <YAxis allowDecimals={false} tick={AXIS_TICK} stroke="var(--border-functional)" />
              <Tooltip />
              <Bar
                dataKey="count"
                name="Materials"
                fill="var(--chart-1)"
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="text-sm text-muted">
          {statuses.map((status) => `${status.name}: ${status.count}`).join(' · ')}
        </p>
      </ChartCard>
      <ChartCard title="Most used published resources (opens and downloads)">
        {data.top_resources.length === 0 ? (
          <p className="text-sm text-muted">No resource has been opened in this range.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th scope="col">Title</th>
                <th scope="col" className="text-right">
                  Opens
                </th>
              </tr>
            </thead>
            <tbody>
              {data.top_resources.map((resource) => (
                <tr key={resource.resource_id} className="border-t border-line">
                  <td className="py-1">{resource.title}</td>
                  <td className="py-1 text-right">{resource.opens}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </ChartCard>
    </>
  )
}

/** API-38: platform totals. Counts only, nothing about any one person. */
export function AnalyticsPage() {
  const [filters, setFilters] = useState<DateFilters>({})
  const query = useAdminAnalytics(filters)
  return (
    <>
      <h1>Analytics</h1>
      <div className="grid gap-3 sm:grid-cols-2">
        <DateRangeFields value={filters} onChange={setFilters} />
      </div>
      {query.isPending && <Loading />}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {query.isSuccess && <Results data={query.data} />}
    </>
  )
}
