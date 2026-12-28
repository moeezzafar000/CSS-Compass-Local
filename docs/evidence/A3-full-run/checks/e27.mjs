import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const { browser, page, errs } = await open('student3@example.test')
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(800) }
await page.goto(`${BASE}/practice`); await settle()
await page.getByText(process.argv[3]).first().click()
await page.selectOption('select', { label: '5 questions' }).catch(() => {})
await page.click('text=Start practice'); await page.waitForURL(/attempts\//); await settle()
const n = Number((await text(page)).match(/OF (\d+)/)?.[1] ?? 1)
const body = 'Education shapes how a society reasons. First, schools give common skills. Second, they open opportunity. Finally, these effects add up over a generation, so investing in them matters.'
for (let i = 0; i < n; i++) {
  const t = await text(page)
  console.log(`Q${i+1}:`, t.slice(0, 160))
  if (t.includes('Choose one answer')) await page.locator('label').filter({ hasText: /^A/ }).first().click()
  else await page.fill('textarea', t.includes('numeric') ? '10' : body)
  await page.waitForFunction(() => /Answered and saved|Saved/i.test(document.body.innerText), null, { timeout: 15000 }).catch(() => console.log('no saved msg'))
  await page.waitForTimeout(1500)
  if (i < n - 1) await page.click('text=Next question')
}
await page.click('button:has-text("Review and submit") >> nth=0'); await page.waitForTimeout(500)
await page.click('text=Submit answers')
await page.waitForFunction(() => /Review your answers/.test(document.body.innerText), null, { timeout: 120000 })
await settle()
await page.screenshot({ path: path.join(OUT, `result-${process.argv[3].replace(/\W+/g,'-')}.png`), fullPage: true })
console.log((await text(page)).slice(0, 1800)); console.log(errs); await browser.close()
