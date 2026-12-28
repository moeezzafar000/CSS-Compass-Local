import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Wordmark } from '@/components/brand/Wordmark'
import { buttonClass } from '@/components/ui/buttonClass'
import { ThemeToggle } from '@/components/ui/ThemeToggle'

/**
 * The signed-out frame: wordmark, theme switch, "Sign in" and "Create account" in the
 * header, and the dark green footer. Used by the landing, 404 and auth pages.
 */
export function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="flex items-center justify-between border-b border-line px-6 py-3 md:px-10">
        <Wordmark />
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Link to="/login" className="px-3 text-[15px] font-semibold text-heading">
            Sign in
          </Link>
          <Link to="/register" className={buttonClass('primary')}>
            Create account
          </Link>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="bg-[#183d32] px-6 py-8 text-[13px] text-[#f4f1e8] md:px-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <span className="font-display text-base tracking-[0.12em] uppercase">CSS Compass AI</span>
          <span>CSS Compass AI. Academic project, not affiliated with or endorsed by FPSC.</span>
        </div>
      </footer>
    </div>
  )
}
