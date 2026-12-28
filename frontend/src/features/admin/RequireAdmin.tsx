import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Alert } from '@/components/ui/Alert'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { RequireAuth } from '@/features/auth/RequireAuth'
import { useAuth } from '@/features/auth/useAuth'

function AdminOnly({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  if (user?.role === 'ADMIN') return <>{children}</>
  return (
    <AuthLayout title="Administrators only">
      <Alert tone="error">Your account does not have access to this page.</Alert>
      <p className="text-center text-sm">
        <Link to="/" className="font-medium text-action underline underline-offset-2">
          Back to home
        </Link>
      </p>
    </AuthLayout>
  )
}

/** The role comes from GET /me. This only hides pages: the server checks every call. */
export function RequireAdmin({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <AdminOnly>{children}</AdminOnly>
    </RequireAuth>
  )
}
