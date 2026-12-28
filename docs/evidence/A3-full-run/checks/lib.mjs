import { createRequire } from 'node:module'
const { chromium } = createRequire(`${process.cwd()}/`)('playwright-core')
export const BASE = 'http://localhost:5173'
export async function open(email) {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 } })
  const page = await ctx.newPage()
  const errs = []
  page.on('response', (r) => { if (r.status() >= 500) errs.push(`HTTP ${r.status()} ${r.url()}`) })
  page.on('pageerror', (e) => errs.push(String(e)))
  await page.goto(`${BASE}/login`)
  await page.fill('input[type=email]', email)
  await page.fill('input[type=password]', 'Passw0rd-Seed-Only')
  await page.click('button[type=submit]')
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  await page.waitForLoadState('networkidle')
  return { browser, page, errs }
}
export const text = async (page) => (await page.innerText('main')).replace(/\n+/g, ' | ')
