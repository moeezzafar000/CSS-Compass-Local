import { useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'

import { Wordmark } from '@/components/brand/Wordmark'
import { Button } from '@/components/ui/Button'
import { ThemeToggle } from '@/components/ui/ThemeToggle'
import { useAuth } from '@/features/auth/useAuth'

import { Footer } from './Footer'
import { MAIN_ID, SkipLink } from './SkipLink'

const NAV = [
  { to: '/', text: 'Overview', end: true, students: false },
  { to: '/study', text: 'Study', end: false, students: false },
  { to: '/practice', text: 'Practice', end: false, students: true },
  { to: '/current-affairs', text: 'Current affairs', end: false, students: false },
  { to: '/lectures', text: 'Lectures', end: false, students: false },
  { to: '/progress', text: 'Progress', end: false, students: true },
  { to: '/recommendations', text: 'Study next', end: false, students: true },
  { to: '/study/past-papers', text: 'Past papers', end: false, students: false },
  { to: '/trends', text: 'Topic trends', end: false, students: true },
  { to: '/assistant', text: 'Assistant', end: false, students: true },
  { to: '/account', text: 'Account', end: false, students: false },
]

/**
 * The signed-in frame: wordmark, top navigation, theme switch and log out.
 * Links appear only for pages that exist, so nothing leads to a dead end.
 */
export function AppShell({
  children,
  width = 'max-w-6xl',
}: {
  children: ReactNode
  width?: string
}) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [leaving, setLeaving] = useState(false)

  async function onLogout() {
    setLeaving(true)
    try {
      await logout()
    } catch {
      // logout() already cleared the local session; nothing else to show.
    }
    navigate('/login', { replace: true })
  }

  return (
    <div className="portal">
      <SkipLink />
      <header className="rail">
        <div className="flex items-center justify-between">
          <Wordmark />
          <button
            type="button"
            className="menu"
            aria-controls="student-nav"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Close' : 'Menu'}
          </button>
        </div>
        <div
          className="rail-body"
          data-open={open}
          id="student-nav"
          onKeyDown={(e) => {
            if (e.key === 'Escape') setOpen(false)
          }}
        >
          <nav aria-label="Main">
            {['Workspace', 'Study library', 'Your progress'].map((label, i) => (
              <div key={label}>
                <p className="eyebrow">{label}</p>
                {(
                  [
                    ['/', '/practice', '/assistant'],
                    ['/study', '/study/past-papers', '/lectures', '/current-affairs', '/trends'],
                    ['/progress', '/recommendations', '/account'],
                  ][i] ?? []
                ).map((to) => {
                  const item = NAV.find((n) => n.to === to)!
                  if (item.students && user?.role !== 'STUDENT') return null
                  return (
                    <NavLink
                      key={to}
                      to={to}
                      end={
                        item.end ||
                        (to === '/study' && location.pathname.startsWith('/study/past-papers'))
                      }
                      onClick={() => setOpen(false)}
                    >
                      {item.text}
                    </NavLink>
                  )
                })}
              </div>
            ))}
            {user?.role === 'ADMIN' && <NavLink to="/admin">Admin</NavLink>}
          </nav>
          <div className="rail-tools">
            <ThemeToggle />
            <Button variant="secondary" onClick={onLogout} disabled={leaving}>
              {leaving ? 'Signing out…' : 'Log out'}
            </Button>
          </div>
        </div>
      </header>
      <div className="flex min-w-0 flex-1 flex-col">
        <main id={MAIN_ID} tabIndex={-1} className={windowWidth(width)}>
          {children}
        </main>
        <Footer width={width} />
      </div>
    </div>
  )
}
function windowWidth(width: string) {
  return 'mx-auto w-full flex-1 space-y-6 px-6 py-8 md:px-10 ' + width
}
