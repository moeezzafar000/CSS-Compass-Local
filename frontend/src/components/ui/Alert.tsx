import type { ReactNode } from 'react'

type Tone = 'error' | 'info' | 'success' | 'warning'

const TONES: Record<Tone, string> = {
  error: 'border-error bg-error-surface text-error',
  info: 'border-info bg-info-surface text-info',
  success: 'border-success bg-success-surface text-success',
  warning: 'border-warning bg-warning-surface text-warning',
}

export function Alert({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-sm border-l-4 px-4 py-3 text-[15px] ${TONES[tone]}`}
    >
      {children}
    </div>
  )
}
