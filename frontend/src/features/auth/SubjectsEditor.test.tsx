import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { SubjectsEditor } from './SubjectsEditor'

describe('SubjectsEditor', () => {
  it('adds a trimmed subject and rejects an empty one', async () => {
    const onChange = vi.fn()
    render(<SubjectsEditor subjects={['Law']} onChange={onChange} />)
    const user = userEvent.setup()

    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByText('Enter a subject name.')).toBeInTheDocument()
    expect(onChange).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('Add a subject'), '  History ')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(onChange).toHaveBeenCalledWith(['Law', 'History'])
  })
})
