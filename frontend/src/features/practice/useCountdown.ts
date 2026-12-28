import { useEffect, useRef, useState } from 'react'

/**
 * Seconds left, counted from the server's own figure (deadline minus server_time), never from
 * the browser clock. performance.now() measures time passed since the figure arrived.
 * Returns null for an untimed attempt.
 */
export function useCountdown(initialSeconds: number | null, onZero: () => void): number | null {
  const [left, setLeft] = useState(initialSeconds)
  const zero = useRef(onZero)
  useEffect(() => {
    zero.current = onZero
  })

  useEffect(() => {
    if (initialSeconds === null) return
    const startedAt = performance.now()
    let fired = false
    const tick = () => {
      const next = Math.max(0, Math.ceil(initialSeconds - (performance.now() - startedAt) / 1000))
      setLeft(next)
      if (next === 0 && !fired) {
        fired = true
        zero.current()
      }
    }
    tick()
    const timer = setInterval(tick, 500)
    return () => clearInterval(timer)
  }, [initialSeconds])

  return left
}

export function formatClock(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  const mm = String(m).padStart(h > 0 ? 2 : 1, '0')
  const ss = String(s).padStart(2, '0')
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}
