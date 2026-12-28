import type { ReactNode } from 'react'

export type BadgeTone = 'success' | 'info' | 'warning' | 'error' | 'neutral'

const TONES: Record<BadgeTone, string> = {
  success: 'bg-success-surface text-success',
  info: 'bg-info-surface text-info',
  warning: 'bg-warning-surface text-warning',
  error: 'bg-error-surface text-error',
  neutral: 'bg-neutral-surface text-neutral',
}

/** Small status label. Colour is never the only cue: always pass a text label. */
export function Badge({ tone = 'neutral', children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}
    >
      {children}
    </span>
  )
}
