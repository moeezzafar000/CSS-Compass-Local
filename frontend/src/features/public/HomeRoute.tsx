import { HomePage } from '@/features/auth/HomePage'
import { RequireAuth } from '@/features/auth/RequireAuth'
import { useAuth } from '@/features/auth/useAuth'

import { LandingPage } from './LandingPage'

/** "/" shows the landing page to visitors and the home page to signed-in users. */
export function HomeRoute() {
  const { status } = useAuth()
  if (status === 'anonymous') return <LandingPage />
  return (
    <RequireAuth>
      <HomePage />
    </RequireAuth>
  )
}
