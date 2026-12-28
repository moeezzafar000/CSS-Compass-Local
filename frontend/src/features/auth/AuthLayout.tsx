import type { ReactNode } from 'react'

import { PublicLayout } from '@/components/layout/PublicLayout'

export function AuthLayout({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children: ReactNode
}) {
  return (
    <PublicLayout>
      <div className="flex items-start justify-center px-4 py-16">
        <div className="w-full max-w-md space-y-5 rounded-lg border border-line bg-surface p-8">
          <div className="space-y-1">
            <h1>{title}</h1>
            {description && <p className="text-muted">{description}</p>}
          </div>
          {children}
        </div>
      </div>
    </PublicLayout>
  )
}
