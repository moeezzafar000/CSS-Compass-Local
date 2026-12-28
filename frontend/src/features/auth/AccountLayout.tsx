import { Outlet } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'

export function AccountLayout() {
  return (
    <AppShell width="max-w-xl">
      <Outlet />
    </AppShell>
  )
}
