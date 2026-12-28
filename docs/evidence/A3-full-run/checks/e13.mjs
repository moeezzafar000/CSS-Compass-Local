import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const { browser, page, errs } = await open('reviewer@example.test')
await page.goto(`${BASE}/admin/materials/new`); await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200)
await page.getByLabel('Type').selectOption({ label: 'Note' })
await page.getByLabel('Title').fill('Synthetic test PDF note (grain audit)')
await page.getByLabel('Subject').selectOption({ label: 'Pakistan Affairs' }); await page.waitForTimeout(800)
await page.getByLabel('Economy of Pakistan').check()
await page.getByLabel('Source', { exact: true }).selectOption({ index: 2 })
await page.setInputFiles('input[type=file]', process.argv[3]); await page.waitForTimeout(2500)
await page.screenshot({ path: path.join(OUT, 'admin-pdf-upload.png'), fullPage: true })
console.log((await text(page)).slice(-700))
const save = page.getByRole('button', { name: /save|create/i }).first()
console.log(await page.$$eval('main button', a => a.map(x => x.textContent.trim())))
await save.click(); await page.waitForTimeout(2500)
console.log('after save:', page.url(), (await text(page)).slice(0, 500))
console.log(errs); await browser.close()
