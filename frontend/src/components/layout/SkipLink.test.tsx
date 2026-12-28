import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { MAIN_ID, SkipLink } from './SkipLink'

describe('SkipLink (NFR-07 keyboard)', () => {
  it('is the first tab stop and moves focus past the navigation to the content', async () => {
    const user = userEvent.setup()
    render(
      <>
        <SkipLink />
        <nav>
          <a href="/study">Study</a>
          <a href="/practice">Practice</a>
        </nav>
        <main id={MAIN_ID} tabIndex={-1}>
          <button>First control in the page</button>
        </main>
      </>,
    )
    await user.tab()
    const link = screen.getByRole('link', { name: 'Skip to main content' })
    expect(link).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(screen.getByRole('main')).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'First control in the page' })).toHaveFocus()
  })
})
