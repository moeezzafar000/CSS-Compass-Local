import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
let { browser, page, errs } = await open('admin@example.test')
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200) }
await page.goto(`${BASE}/admin/paper-inventory`); await settle()
console.log(await page.$$eval('main input, main select', a => a.map(x => `${x.tagName} ${x.type||''} ${x.name||''} label=${(x.labels&&x.labels[0]||{}).textContent||''}`)))
await page.getByLabel('Subject', { exact: true }).selectOption({ label: 'Pakistan Affairs' }); await settle()
await page.getByLabel('Year').fill('2022')
await page.getByLabel('Status').selectOption({ label: 'Paper not available' })
await page.getByLabel('Reason').fill('The FPSC link for this paper answered 404 on 27 Dec 2026.')
await page.getByRole('button', { name: 'Save paper' }).click(); await settle()
await page.getByLabel('Year').fill('2024')
await page.getByLabel('Status').selectOption({ label: 'Paper held' })
await page.getByLabel('Questions in the real paper').fill('8')
await page.getByRole('button', { name: 'Save paper' }).click(); await settle()
await page.screenshot({ path: path.join(OUT, 'admin-paper-inventory.png'), fullPage: true })
const t = await text(page); console.log(t.slice(t.indexOf('Add or change a paper')).slice(0, 900))
console.log(errs); await browser.close()
;({ browser, page, errs } = await open('student1@example.test'))
await page.goto(`${BASE}/trends`); await settle()
console.log(await page.$$eval('main button, main [role=tab], main select', a => a.map(x => x.tagName+':'+x.textContent.trim().slice(0,30)).slice(0, 12)))
await browser.close()
