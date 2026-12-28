import { open, text, BASE } from './lib.mjs'
const { browser, page, errs } = await open('student1@example.test')
const settle = async () => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200) }
await page.goto(`${BASE}/study`); await settle()
await page.getByText('Pakistan Affairs').first().click(); await settle()
await page.getByText('Freedom movement').first().click(); await settle()
const t = await text(page); console.log(t.slice(0, 200)); console.log('notes listed:', (t.match(/READING NOTE|Note ·/g)||[]).length, (await page.$$eval('main a[href*="/study/materials/"]', a => a.map(x => x.textContent.trim().slice(0,60)))).join(' || '))
await page.goto(`${BASE}/assistant`); await settle()
const sels = await page.$$('select'); await sels[0].selectOption({ label: 'Pakistan Affairs' }); await page.waitForTimeout(500); await sels[1].selectOption({ label: 'Freedom movement' })
await page.fill('textarea', 'Why was the Lahore Resolution important?'); await page.click('button:has-text("Ask")'); await page.waitForTimeout(2500)
await page.waitForFunction(() => !/Searching…/.test(document.body.innerText), null, { timeout: 60000 })
const a = await text(page); console.log(a.slice(a.indexOf('Retrieved guidance'), a.indexOf('Retrieved guidance') + 900))
// lectures iframes
await page.goto(`${BASE}/lectures`); await settle()
const links = await page.$$eval('main a[href^="/lectures/"]', a => [...new Set(a.map(x => x.getAttribute('href')))])
console.log('lecture links', links.length)
let ok = 0
for (const l of links) { await page.goto(`${BASE}${l}`); await settle(); const f = await page.$$eval('iframe', x => x.map(i => i.src)); if (f.some(s => /youtube(-nocookie)?\.com\/embed/.test(s))) ok++ }
console.log('lecture pages with a YouTube embed:', ok, 'of', links.length)
console.log(errs); await browser.close()
