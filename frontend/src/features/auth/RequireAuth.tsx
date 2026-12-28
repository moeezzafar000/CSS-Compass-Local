import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { Alert } from '@/components/ui/Alert'

import { AuthLayout } from './AuthLayout'
import { useAuth } from './useAuth'

/**
 * Wrap any route that needs a signed-in user. No session (401) redirects to /login and
 * remembers where the person was going; an inactive account (403 ACCOUNT_INACTIVE) gets
 * a message instead of the page.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return (
      <p role="status" className="p-8 text-center text-sm text-muted">
        Loading…
      </p>
    )
  }
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  if (status === 'inactive') {
    return (
      <AuthLayout title="Account not active">
        <Alert tone="error">
          This account is not active, so you cannot use the app right now. Contact an administrator
          if you think this is a mistake.
        </Alert>
      </AuthLayout>
    )
  }
  if (status === 'error') {
    return (
      <AuthLayout title="Something went wrong">
        <Alert tone="error">We could not check your session. Reload the page to try again.</Alert>
      </AuthLayout>
    )
  }
  return <>{children}</>
}
