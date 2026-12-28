import { Route } from 'react-router'

import { AccountLayout } from './AccountLayout'
import { ChangePasswordPage } from './ChangePasswordPage'
import { DeleteAccountPage } from './DeleteAccountPage'
import { ProfilePage } from './ProfilePage'
import { RequireAuth } from './RequireAuth'

export const accountRoutes = (
  <Route
    path="/account"
    element={
      <RequireAuth>
        <AccountLayout />
      </RequireAuth>
    }
  >
    <Route index element={<ProfilePage />} />
    <Route path="password" element={<ChangePasswordPage />} />
    <Route path="delete" element={<DeleteAccountPage />} />
  </Route>
)
