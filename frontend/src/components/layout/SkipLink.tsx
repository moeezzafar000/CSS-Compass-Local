import type { MouseEvent } from 'react'

export const MAIN_ID = 'main-content'

/**
 * The first stop for keyboard users: it jumps past the header and navigation (about 14 tab
 * stops) straight to the page content (NFR-07, WCAG 2.4.1). Hidden until it has focus.
 */
export function SkipLink() {
  function onClick(event: MouseEvent<HTMLAnchorElement>) {
    const main = document.getElementById(MAIN_ID)
    if (!main) return
    event.preventDefault() // move focus without changing the address
    main.focus()
  }
  return (
    <a
      href={`#${MAIN_ID}`}
      onClick={onClick}
      className="sr-only rounded-md bg-surface px-4 py-2 text-[15px] font-semibold text-heading shadow-lg focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50"
    >
      Skip to main content
    </a>
  )
}
