import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { ReviewActions } from './ReviewActions'

describe('ReviewActions', () => {
  it('lets an admin restore a withdrawn item, with a reason', async () => {
    const onDecide = vi.fn()
    const user = userEvent.setup()
    render(<ReviewActions status="WITHDRAWN" name="Notes" busy={false} onDecide={onDecide} />)
    await user.click(screen.getByRole('button', { name: 'Restore as draft: Notes' }))
    await user.click(screen.getByRole('button', { name: /confirm/i }))
    expect(onDecide).not.toHaveBeenCalled()
    await user.type(screen.getByRole('textbox'), 'Withdrawn by mistake')
    await user.click(screen.getByRole('button', { name: /confirm/i }))
    expect(onDecide).toHaveBeenCalledWith('RESTORE', 'Withdrawn by mistake')
  })
})
