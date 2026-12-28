import type { HTMLAttributes } from 'react'

/** A white surface with a subtle border: the Aspirant card. */
export function Card({ className = '', ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={`rounded-lg border border-line bg-surface p-5 ${className}`.trim()}
      {...props}
    />
  )
}
