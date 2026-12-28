import { useId, type ReactNode } from 'react'

export function ChartCard({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      className="min-w-0 space-y-4 rounded-2xl border border-line bg-surface p-4 sm:p-5"
    >
      <h2 id={id} className="text-xl">
        {title}
      </h2>
      {children}
    </section>
  )
}
