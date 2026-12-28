import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const { browser, page, errs } = await open('student1@example.test')
await page.goto(`${BASE}/assistant`); await page.waitForLoadState('networkidle')
const sels = await page.$$('select')
await sels[0].selectOption({ label: 'Pakistan Affairs' }); await page.waitForTimeout(600)
await sels[1].selectOption({ label: 'Economy of Pakistan' })
await page.fill('textarea', 'How were provincial grain stores audited each winter?')
await page.click('button:has-text("Ask")')
await page.waitForTimeout(2500)
await page.waitForFunction(() => !/Searching…/.test(document.body.innerText), null, { timeout: 60000 })
await page.screenshot({ path: path.join(OUT, 'assistant-pdf-text.png'), fullPage: true })
const t = await text(page); console.log(t.slice(t.indexOf('Retrieved guidance')))
console.log(errs); await browser.close()
