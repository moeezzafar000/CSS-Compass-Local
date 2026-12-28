/** Synthetic subjects, topics and sources behind the admin pickers, and how a test picks them. */
import { screen } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'

import { SOURCE, SUBJECT, TOPIC } from './adminData'
import { json } from './renderApp'

export const SUBJECT_NAME = 'Pakistan Affairs'
export const TOPIC_NAME = 'Indus system'
export const SOURCE_NAME = 'Team notes (CSS Compass AI team)'

const topics = () =>
  json({ items: [{ id: TOPIC, subject_id: SUBJECT, code: 'IND', name: TOPIC_NAME }] })

export const CATALOGUE = {
  'GET /subjects': () => json({ items: [{ id: SUBJECT, code: 'PA', name: SUBJECT_NAME }] }),
  'GET /topics': topics,
  [`GET /topics?subject_id=${SUBJECT}`]: topics,
  'GET /admin/sources': () =>
    json([{ id: SOURCE, title: 'Team notes', publisher: 'CSS Compass AI team' }]),
}

/** Choose an option once its list has arrived. */
export async function choose(user: UserEvent, label: string, option: string) {
  const found = await screen.findByRole('option', { name: option })
  await user.selectOptions(screen.getByLabelText(label), found)
}

export async function tick(user: UserEvent, name: string) {
  await user.click(await screen.findByRole('checkbox', { name }))
}

export async function pickPlacement(user: UserEvent) {
  await choose(user, 'Subject', SUBJECT_NAME)
  await tick(user, TOPIC_NAME)
  await choose(user, 'Source', SOURCE_NAME)
}
