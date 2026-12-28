import { useEffect, useRef, type KeyboardEvent, type ReactNode } from 'react'

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * A modal over the quiz. Focus moves into it and stays there: Tab and Shift+Tab cycle through
 * its controls instead of reaching the page behind the overlay (NFR-07). Escape calls
 * `onCancel` when given. When it closes, focus goes back to where it was.
 */
export function Dialog({
  title,
  children,
  onCancel,
}: {
  title: string
  children: ReactNode
  onCancel?: () => void
}) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const before = document.activeElement
    ref.current?.focus()
    return () => {
      if (before instanceof HTMLElement && before.isConnected) before.focus()
    }
  }, [])

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      onCancel?.()
      return
    }
    if (event.key !== 'Tab' || !ref.current) return
    const controls = [...ref.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
    if (controls.length === 0) {
      event.preventDefault()
      return
    }
    const first = controls[0]
    const last = controls[controls.length - 1]
    const active = document.activeElement
    if (event.shiftKey && (active === first || active === ref.current)) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && active === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-heading/60 p-4">
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className="w-full max-w-md space-y-4 rounded-lg bg-surface p-6 shadow-lg"
      >
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  )
}
