import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { Dialog } from './Dialog'

function Page({ onCancel }: { onCancel?: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <a href="/practice">Exit</a>
      <button onClick={() => setOpen(true)}>Review and submit</button>
      {open && (
        <Dialog
          title="Submit your answers?"
          onCancel={() => {
            onCancel?.()
            setOpen(false)
          }}
        >
          <button onClick={() => setOpen(false)}>Keep working</button>
          <button>Submit answers</button>
        </Dialog>
      )}
    </>
  )
}

describe('Dialog (NFR-07 keyboard)', () => {
  it('keeps Tab and Shift+Tab inside the dialog', async () => {
    const user = userEvent.setup()
    render(<Page />)
    await user.click(screen.getByRole('button', { name: 'Review and submit' }))
    expect(screen.getByRole('dialog', { name: 'Submit your answers?' })).toHaveFocus()

    await user.tab()
    expect(screen.getByRole('button', { name: 'Keep working' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Submit answers' })).toHaveFocus()
    await user.tab() // wraps, never reaching "Exit" behind the overlay
    expect(screen.getByRole('button', { name: 'Keep working' })).toHaveFocus()
    await user.tab({ shift: true })
    expect(screen.getByRole('button', { name: 'Submit answers' })).toHaveFocus()
  })

  it('Shift+Tab from the dialog itself goes to its last control', async () => {
    const user = userEvent.setup()
    render(<Page />)
    await user.click(screen.getByRole('button', { name: 'Review and submit' }))
    await user.tab({ shift: true })
    expect(screen.getByRole('button', { name: 'Submit answers' })).toHaveFocus()
  })

  it('Escape cancels and focus returns to the button that opened it', async () => {
    const onCancel = vi.fn()
    const user = userEvent.setup()
    render(<Page onCancel={onCancel} />)
    const opener = screen.getByRole('button', { name: 'Review and submit' })
    await user.click(opener)
    await user.tab()
    await user.keyboard('{Escape}')
    expect(onCancel).toHaveBeenCalledOnce()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(opener).toHaveFocus()
  })
})
