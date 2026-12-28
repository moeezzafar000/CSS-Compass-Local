import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import {
  getAdminAnalytics,
  getMyAnalytics,
  type DateFilters,
  type MyFilters,
} from '@/api/analytics'

export const FILTER_DELAY_MS = 300

/** The value as it was once it stopped changing for `delay` ms. */
export function useDebounced<T>(value: T, delay = FILTER_DELAY_MS): T {
  const [settled, setSettled] = useState(value)
  // Compared as text, so a new object with the same filters does not restart the wait.
  const key = JSON.stringify(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(JSON.parse(key) as T), delay)
    return () => clearTimeout(timer)
  }, [key, delay])
  return settled
}

export function useMyAnalytics(filters: MyFilters, enabled = true) {
  const settled = useDebounced(filters)
  return useQuery({
    enabled: enabled && !(settled.from && settled.to && settled.from > settled.to),
    queryKey: ['me', 'analytics', settled],
    queryFn: ({ signal }) => getMyAnalytics(settled, signal),
  })
}

export function useAdminAnalytics(filters: DateFilters) {
  const settled = useDebounced(filters)
  return useQuery({
    queryKey: ['admin', 'analytics', settled],
    queryFn: ({ signal }) => getAdminAnalytics(settled, signal),
  })
}
