/// <reference types="node" />

import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

/** A1.21 (NFR-07): text colour tokens meet WCAG 2 contrast on the backgrounds they sit on. */

const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8')

function tokens(block: string): Record<string, string> {
  const found: Record<string, string> = {}
  for (const match of block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/gi)) {
    found[match[1]] = match[2]
  }
  return found
}

function block(selector: string): Record<string, string> {
  const start = css.indexOf(selector)
  expect(start).toBeGreaterThanOrEqual(0)
  return tokens(css.slice(start, css.indexOf('}', start)))
}

function luminance(hex: string): number {
  const channel = (offset: number) => {
    const s = parseInt(hex.slice(offset, offset + 2), 16) / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const THEMES = {
  light: block(':root {'),
  dark: block(":root[data-theme='dark'] {"),
}
const TEXT = ['text-primary', 'text-heading', 'text-secondary', 'accent-text']
const STATUS = ['success', 'info', 'warning', 'error', 'neutral']

describe.each(Object.entries(THEMES))('%s theme tokens', (_, theme) => {
  it.each(TEXT)('%s is at least 4.5:1 on the canvas and on a surface', (name) => {
    for (const background of ['bg-canvas', 'bg-surface']) {
      expect(ratio(theme[name], theme[background])).toBeGreaterThanOrEqual(4.5)
    }
  })

  it.each(STATUS)('%s text is at least 4.5:1 on its own surface', (name) => {
    expect(ratio(theme[`${name}-text`], theme[`${name}-surface`])).toBeGreaterThanOrEqual(4.5)
  })

  it('the button text is at least 4.5:1 on the primary action colour', () => {
    expect(ratio(theme['action-on-primary'], theme['action-primary'])).toBeGreaterThanOrEqual(4.5)
  })
})

it('the decorative brass is not used for text: it is under 3:1 on the light canvas', () => {
  // Borders and rules only. Text uses --accent-text (text-brass-text).
  expect(ratio(THEMES.light['accent-decorative'], THEMES.light['bg-canvas'])).toBeLessThan(3)
})

it('the system dark theme and the chosen dark theme use the same tokens', () => {
  expect(block(":root:not([data-theme='light']) {")).toEqual(THEMES.dark)
})
