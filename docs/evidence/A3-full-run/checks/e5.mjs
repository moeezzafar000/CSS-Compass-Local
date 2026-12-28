import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const THIN = 'The Lahore Resolution was passed in 1940 at a session of the Muslim League held at Lahore. It demanded that the Muslim-majority areas of India should become independent states. It was an important event in the history of Pakistan and Muslims were very happy about it.'
const { browser, page, errs } = await open('student2@example.test')
const snap = (n, full=true) => page.screenshot({ path: path.join(OUT, n + '.png'), fullPage: full })
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(600) }
await page.goto(`${BASE}/practice`); await settle()
await page.getByText('Pakistan Affairs').first().click()
await page.getByLabel('Freedom movement').check()
await page.selectOption('select', { label: '5 questions' })
await page.click('text=Start practice'); await page.waitForURL(/attempts\//); await settle()
for (let i = 0; i < 4; i++) {
  const t = await text(page)
  if (t.includes('Choose one answer')) { const want = t.includes('Which site hosted') ? 'Minto Park' : '10'; await page.locator('label', { hasText: want }).first().click() }
  else if (t.includes('Feedback only')) await page.fill('textarea', THIN)
  else await page.fill('textarea', '1940')
  await page.waitForFunction(() => /Answered and saved|Saved/i.test(document.body.innerText), null, { timeout: 15000 })
  await page.waitForTimeout(1600)
  if (i < 3) await page.click('text=Next question')
}
await page.click('button:has-text("Review and submit") >> nth=0'); await page.waitForTimeout(500)
await page.click('text=Submit answers')
await page.waitForFunction(() => /Review your answers/.test(document.body.innerText), null, { timeout: 180000 })
await settle()
await page.goto(`${BASE}/recommendations`); await settle(); await page.waitForTimeout(1000)
await snap('study-next-review-concepts')
const t = await text(page); const i = t.indexOf('Review these concepts')
console.log(i < 0 ? 'NO "Review these concepts" SECTION' : t.slice(i, i + 1800))
console.log((await page.$$eval('main a', a => a.map(x => x.textContent.trim().slice(0,70)+' -> '+x.getAttribute('href')))).filter(x=>/Review this concept/.test(x)))
// follow one link
const link = page.locator('a', { hasText: 'Review this concept' }).first()
if (await link.count()) { await link.click(); await settle(); console.log('opened:', (await text(page)).slice(0, 200)); await snap('review-concept-note-opened') }
console.log(errs)
await browser.close()
