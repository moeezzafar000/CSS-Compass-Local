import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'

import { Alert } from './Alert'
import { Badge } from './Badge'
import { Button, ButtonLink } from './Button'
import { PageHeader } from './PageHeader'
import { ProgressBar } from './ProgressBar'
import { ThemeToggle } from './ThemeToggle'

afterEach(() => {
  delete document.documentElement.dataset.theme
  localStorage.clear()
})

describe('shared components', () => {
  it('renders a button and a link that looks like one', () => {
    render(
      <MemoryRouter>
        <Button variant="secondary">Save</Button>
        <ButtonLink to="/x">Open</ButtonLink>
      </MemoryRouter>,
    )
    expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open' })).toHaveAttribute('href', '/x')
  })

  it('announces errors as alerts and other tones as status', () => {
    render(
      <>
        <Alert tone="error">Broke</Alert>
        <Alert tone="success">Saved</Alert>
      </>,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Broke')
    expect(screen.getByRole('status')).toHaveTextContent('Saved')
  })

  it('shows the status as text, not colour alone', () => {
    render(<Badge tone="warning">Pending review</Badge>)
    expect(screen.getByText('Pending review')).toBeInTheDocument()
  })

  it('shows a page header with overline and action', () => {
    render(<PageHeader overline="Academic content" title="Materials" action={<b>Go</b>} />)
    expect(screen.getByRole('heading', { name: 'Materials' })).toBeInTheDocument()
    expect(screen.getByText('Academic content')).toBeInTheDocument()
  })

  it('draws an empty track when there is no data, never a 0 value', () => {
    render(<ProgressBar value={null} label="Pakistan Affairs" />)
    expect(screen.getByRole('progressbar', { name: 'Pakistan Affairs' })).not.toHaveAttribute(
      'aria-valuenow',
    )
  })

  it('switches theme and remembers it', async () => {
    render(<ThemeToggle />)
    await userEvent.setup().click(screen.getByRole('button', { name: /switch to/i }))
    const theme = document.documentElement.dataset.theme
    expect(['light', 'dark']).toContain(theme)
    expect(localStorage.getItem('theme')).toBe(theme)
  })
})
