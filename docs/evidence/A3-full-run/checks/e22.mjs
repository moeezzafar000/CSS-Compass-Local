import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const { browser, page, errs } = await open('student3@example.test')
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(1000) }
await page.goto(`${BASE}/practice/writing`); await settle()
console.log((await text(page)).slice(0, 250))
await page.getByRole('button', { name: /Write an answer/ }).first().click().catch(async () => page.getByText('Write an answer').first().click())
await page.waitForURL(/attempts\//, { timeout: 15000 }); await settle()
await page.screenshot({ path: path.join(OUT, 'writing-practice-attempt.png'), fullPage: true })
const t = await text(page); console.log('ATTEMPT:', t.slice(0, 600))
await page.fill('textarea', 'This is a short practice answer written for the demo check. It says the question matters and gives one reason, then ends.')
await page.waitForFunction(() => /Answered and saved|Saved/i.test(document.body.innerText), null, { timeout: 15000 })
await page.waitForTimeout(1600)
await page.click('button:has-text("Review and submit") >> nth=0'); await page.waitForTimeout(500)
await page.screenshot({ path: path.join(OUT, 'writing-practice-submit.png') })
await page.click('text=Submit answers')
await page.waitForFunction(() => /Review your answers|Your result|being checked/.test(document.body.innerText), null, { timeout: 60000 })
await page.waitForTimeout(6000)
await page.screenshot({ path: path.join(OUT, 'writing-practice-result.png'), fullPage: true })
console.log('RESULT:', (await text(page)).slice(0, 1200))
console.log(errs); await browser.close()
