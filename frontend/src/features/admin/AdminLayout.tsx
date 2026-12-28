import { Suspense } from 'react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { Wordmark } from '@/components/brand/Wordmark'
import { MAIN_ID, SkipLink } from '@/components/layout/SkipLink'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { ThemeToggle } from '@/components/ui/ThemeToggle'
import { useAuth } from '@/features/auth/useAuth'

const GROUPS = [
  {
    heading: 'Academic content',
    links: [
      { to: '/admin/materials', text: 'Learning materials' },
      { to: '/admin/questions', text: 'Question bank' },
      { to: '/admin/rubrics', text: 'Rubrics' },
      { to: '/admin/paper-inventory', text: 'Past-paper inventory' },
      { to: '/admin/catalogue', text: 'Subjects, topics and sources' },
      { to: '/admin/current-affairs', text: 'Current affairs' },
    ],
  },
  {
    heading: 'Management',
    links: [
      { to: '/admin/analytics', text: 'Analytics' },
      { to: '/admin/users', text: 'Users' },
    ],
  },
]

export function AdminLayout() {
  const { logout, user } = useAuth()
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice

  async function onLogout() {
    try {
      await logout()
    } catch {
      // logout() already cleared the local session.
    }
    navigate('/login', { replace: true })
  }

  return (
    <div className="portal">
      <SkipLink />
      <aside className="rail">
        <div className="flex items-center justify-between">
          <Wordmark subtitle="Administration" />
          <button
            type="button"
            className="menu"
            aria-controls="admin-nav"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Close' : 'Menu'}
          </button>
        </div>
        <div
          className="rail-body"
          id="admin-nav"
          data-open={open}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setOpen(false)
          }}
        >
          <nav aria-label="Admin" onClick={() => setOpen(false)}>
            <NavLink to="/admin" end>
              Overview
            </NavLink>
            {user?.reviewer_capability && (
              <NavLink
                className="block rounded-md bg-sage px-3 py-2 font-medium"
                to="/admin/answer-reviews"
              >
                Answer reviews
              </NavLink>
            )}
            {GROUPS.map((group) => (
              <div key={group.heading} className="space-y-1">
                <p className="eyebrow px-2 pb-1">{group.heading}</p>
                {group.links.map((link) => (
                  <NavLink
                    key={link.to}
                    to={link.to}
                    className={({ isActive }) =>
                      `block rounded-md px-2 py-2 text-[15px] ${isActive ? 'bg-sage font-medium text-heading' : 'text-ink hover:bg-sage'}`
                    }
                  >
                    {link.text}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
          <div className="rail-tools">
            <Button variant="secondary" onClick={onLogout}>
              Log out
            </Button>
            <ThemeToggle />
          </div>
        </div>
      </aside>
      <main
        id={MAIN_ID}
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 space-y-6 px-6 py-8 md:px-10"
      >
        {notice && <Alert tone="success">{notice}</Alert>}
        <Suspense fallback={<p role="status">Loading page…</p>}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}
