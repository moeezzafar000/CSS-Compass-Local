import { open, text, BASE } from './lib.mjs'
import path from 'node:path'
const OUT = process.argv[2]
let { browser, page, errs } = await open('reviewer@example.test')
await page.goto(`${BASE}/admin/current-affairs`); await page.waitForLoadState('networkidle'); await page.waitForTimeout(1500)
for (let n = 0; n < 2; n++) {
  await page.getByRole('button', { name: 'Approve' }).first().click(); await page.waitForTimeout(1500)
  const dlg = page.getByRole('dialog'); if (await dlg.count()) { console.log('dialog:', (await dlg.innerText()).slice(0,300)) ; }
}
console.log((await text(page)).slice(0, 300))
await page.screenshot({ path: path.join(OUT, 'admin-news-approved.png'), fullPage: true })
console.log(errs); await browser.close()
;({ browser, page, errs } = await open('student1@example.test'))
await page.goto(`${BASE}/current-affairs`); await page.waitForLoadState('networkidle'); await page.waitForTimeout(1500)
await page.screenshot({ path: path.join(OUT, 'news-student.png'), fullPage: true })
console.log('STUDENT:', (await text(page)).slice(0, 1500))
console.log(await page.$$eval('main a', a => a.map(x => x.textContent.trim().slice(0,50)+' -> '+x.getAttribute('href')).slice(0,10)))
console.log(errs); await browser.close()
