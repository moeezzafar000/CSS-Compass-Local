import { useLayoutEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'

/** Filters and page live in the address, so a list can be shared and the back button works. */
export function useListParams() {
  const [params, setParams] = useSearchParams()
  const pending = useRef(params)
  useLayoutEffect(() => {
    pending.current = params
  }, [params])
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(pending.current)
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    if (!('page' in changes)) next.delete('page')
    pending.current = next
    setParams(next, { replace: false })
  }

  return { params, page, update }
}
