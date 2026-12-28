import type { ReactNode } from 'react'
import { Navigate } from 'react-router'

import { RequireAuth } from '@/features/auth/RequireAuth'
import { useAuth } from '@/features/auth/useAuth'

function StudentOnly({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user?.role === 'STUDENT' ? <>{children}</> : <Navigate to="/" replace />
}

export function RequireStudent({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <StudentOnly>{children}</StudentOnly>
    </RequireAuth>
  )
}
