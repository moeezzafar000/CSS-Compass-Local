import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
let { browser, page, errs } = await open('reviewer@example.test')
await page.goto(`${BASE}/admin/materials`); await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200)
const row = () => page.locator('li, tr, article, div').filter({ hasText: 'Synthetic test PDF note' }).filter({ has: page.getByRole('button') }).last()
await row().getByRole('button', { name: 'Submit for review' }).click(); await page.waitForTimeout(1500)
await row().getByRole('button', { name: 'Approve' }).click(); await page.waitForTimeout(1500)
const dlg = page.getByRole('dialog'); if (await dlg.count()) { console.log('dialog', (await dlg.innerText()).slice(0,200)); }
console.log((await text(page)).slice(0, 400))
console.log(errs); await browser.close()
