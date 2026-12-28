import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
const { browser, page, errs } = await open('admin@example.test')
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200) }
await page.goto(`${BASE}/admin/catalogue`); await settle()
// subject
await page.getByLabel('Subject code').fill('DEMO-OPT'); await page.getByLabel('Subject name').fill('Demo-run optional subject')
await page.getByLabel('Group').selectOption({ label: 'Optional' }); await page.getByLabel('Subject order').fill('99')
await page.getByRole('button', { name: 'Add a subject' }).click(); await settle()
console.log('subject added:', (await text(page)).includes('Demo-run optional subject'))
// topic
await page.getByLabel('Topic code').fill('PA-99'); await page.getByLabel('Topic name').fill('Demo-run topic'); await page.getByLabel('Topic order').fill('99')
await page.getByLabel('Topics of subject').selectOption({ label: 'Pakistan Affairs' }); await settle()
await page.getByLabel('Topic code').fill('PA-99'); await page.getByLabel('Topic name').fill('Demo-run topic'); await page.getByLabel('Topic order').fill('99')
await page.getByRole('button', { name: 'Add a topic' }).click(); await settle()
console.log('topic added:', (await text(page)).includes('Demo-run topic'))
// source
await page.getByLabel('Publisher').fill('Demo run'); await page.getByLabel('Source title').fill('Demo-run source')
await page.getByLabel('Kind').selectOption({ label: 'Team authored' })
await page.getByLabel('Date accessed').fill('2026-12-28'); await page.getByLabel('Permission basis').fill('Own work for a test')
await page.getByRole('button', { name: 'Add a source' }).click(); await settle()
console.log('source added:', (await text(page)).includes('Demo-run source'))
await page.screenshot({ path: path.join(OUT, 'admin-catalogue-after-adds.png'), fullPage: true })
// rename topic
await page.getByRole('button', { name: 'Rename Demo-run topic' }).click(); await page.waitForTimeout(600)
console.log((await page.locator('main input').evaluateAll(a => a.map(x => x.value)).then(v => v.filter(Boolean).slice(-4))))
// duplicate code is refused
await page.reload(); await settle()
await page.getByLabel('Subject code').fill('PA'); await page.getByLabel('Subject name').fill('Dup'); await page.getByLabel('Subject order').fill('98')
await page.getByRole('button', { name: 'Add a subject' }).click(); await settle()
const t = await text(page); console.log('duplicate msg:', t.match(/[^|]*(already|exists|duplicate)[^|]*/i)?.[0])
console.log(errs); await browser.close()
