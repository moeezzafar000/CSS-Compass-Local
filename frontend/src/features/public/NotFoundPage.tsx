import { Link, useLocation } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { PublicLayout } from '@/components/layout/PublicLayout'
import { buttonClass } from '@/components/ui/buttonClass'
import { useAuth } from '@/features/auth/useAuth'

/** Shown for any route that does not exist. Signed-in users keep the app frame. */
export function NotFoundPage() {
  const { status } = useAuth()
  const { pathname } = useLocation()
  const signedIn = status === 'authenticated'

  if (status === 'loading') {
    return (
      <p role="status" className="p-8 text-center text-sm text-muted">
        Loading…
      </p>
    )
  }

  const body = (
    <div className="mx-auto max-w-xl space-y-4 px-6 py-20 text-center">
      <p className="font-display text-6xl text-brass-text">404</p>
      <h1>Page not found</h1>
      <p className="text-muted">
        There is no page at <code className="break-all text-ink">{pathname}</code>. The link may be
        old or mistyped.
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link to="/" className={buttonClass('primary')}>
          {signedIn ? 'Go to home' : 'Go to the start page'}
        </Link>
        {!signedIn && (
          <Link to="/login" className={buttonClass('secondary')}>
            Sign in
          </Link>
        )}
      </div>
    </div>
  )

  return signedIn ? <AppShell>{body}</AppShell> : <PublicLayout>{body}</PublicLayout>
}
