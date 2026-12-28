// A3 demo rehearsal driver: clicks through the demo script in real Google Chrome and records times,
// what the page said, and screenshots. Not part of the app.
//
// Run (the demo must already be up: bash backend/scripts/demo.sh):
//   mkdir -p /tmp/a3pw && cd /tmp/a3pw && npm init -y && npm i playwright-core
//   node <repo>/docs/evidence/A3/rehearsal.mjs <output-folder>
// Writes <output-folder>/summary.json and numbered PNG screenshots.
import { createRequire } from 'node:module'
import fs from 'node:fs'
import path from 'node:path'

// playwright-core is installed in the folder you run this from, not in the repository.
const { chromium } = createRequire(`${process.cwd()}/`)('playwright-core')

const OUT = path.resolve(process.argv[2] ?? 'run')
fs.mkdirSync(OUT, { recursive: true })
const BASE = 'http://localhost:5173'
const PASSWORD = 'Passw0rd-Seed-Only'

const FIRST_ANSWER =
  'The Lahore Resolution was passed in 1940 at a session of the Muslim League held at Lahore. ' +
  'It demanded that the Muslim-majority areas of India should become independent states. ' +
  'It was an important event in the history of Pakistan and Muslims were very happy about it.'
const SECOND_ANSWER =
  'In March 1940 the All-India Muslim League met at Lahore and passed a resolution asking that the ' +
  'Muslim-majority areas in the north-west and east of India be grouped into independent states, a ' +
  'separate homeland for Muslims. Until then the League had mostly asked for safeguards for Muslims ' +
  'inside a united India, so the resolution changed its political goal to self-determination. The ' +
  'demand gave the League a clear programme and, over the next years, it won mass support among ' +
  'Muslims, which showed in the 1946 elections and led to Pakistan in 1947.'

const steps = []
const problems = []
const notes = [] // 4xx answers, listed for reading: some are expected (401 after sign-out)
let shot = 0
const browser = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 } })
const page = await ctx.newPage()
page.on('console', (m) => { if (m.type() === 'error') problems.push(`console: ${m.text().slice(0, 200)}`) })
page.on('pageerror', (e) => problems.push(`pageerror: ${String(e).slice(0, 200)}`))
page.on('response', (r) => {
  if (r.status() >= 500) problems.push(`HTTP ${r.status()} ${r.request().method()} ${r.url()}`)
  if ([401, 403, 404, 409, 422, 429].includes(r.status())) notes.push(`HTTP ${r.status()} ${r.request().method()} ${r.url()}`)
})

async function snap(name, full = false) {
  shot += 1
  const file = `${String(shot).padStart(2, '0')}-${name}.png`
  await page.screenshot({ path: path.join(OUT, file), fullPage: full })
  return file
}
async function settle() {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(600)
}
async function step(name, fn) {
  const t0 = Date.now()
  let note = ''
  let ok = true
  try {
    note = (await fn()) ?? ''
  } catch (e) {
    ok = false
    note = `FAILED: ${String(e).split('\n')[0]}`
    try { await snap(`FAILED-${name}`) } catch { /* ignore */ }
  }
  const seconds = Number(((Date.now() - t0) / 1000).toFixed(2))
  steps.push({ step: name, ok, seconds, note })
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${seconds.toFixed(1).padStart(6)} s  ${name}  ${note}`)
  return ok
}
const mainText = async () => (await page.innerText('main')).replace(/\n+/g, ' | ')

async function login(email) {
  await page.goto(`${BASE}/login`)
  await page.fill('input[type=email]', email)
  await page.fill('input[type=password]', PASSWORD)
  await page.click('button[type=submit]')
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  await settle()
}

async function startPractice() {
  await page.goto(`${BASE}/practice`)
  await settle()
  await page.getByText('Pakistan Affairs').first().click()
  await page.getByLabel('Freedom movement').check()
  await page.selectOption('select', { label: '5 questions' })
  await page.waitForTimeout(300)
  await snap('practice-setup', true)
  await page.click('text=Start practice')
  await page.waitForURL(/attempts\//)
  await settle()
}

// Answers the four questions of the Freedom movement set whatever order they come in.
async function answerAll(essay) {
  const kinds = []
  for (let i = 0; i < 4; i += 1) {
    const text = await mainText()
    if (text.includes('Choose one answer')) {
      const want = text.includes('Governor-General') ? 'Muhammad Ali Jinnah' : '1940'
      await page.getByRole('radio', { name: new RegExp(`^.*${want}`) }).check().catch(async () => {
        await page.locator('label', { hasText: want }).first().click()
      })
      kinds.push('MCQ')
    } else if (text.includes('Feedback only')) {
      await page.fill('textarea', essay)
      await snap('written-answer-typed')
      kinds.push('WRITTEN')
    } else {
      await page.fill('textarea', '1940')
      kinds.push('SHORT')
    }
    await page.waitForFunction(() => /Answered and saved|Saved/i.test(document.body.innerText), null, { timeout: 15000 })
    await page.waitForTimeout(1600)
    if (i < 3) await page.click('text=Next question')
  }
  return kinds.join(',')
}

async function submitAndWait() {
  await page.click('button:has-text("Review and submit") >> nth=0')
  await page.waitForTimeout(500)
  await snap('submit-dialog')
  const t0 = Date.now()
  await page.click('text=Submit answers')
  await page.waitForFunction(() => /Your answers are being checked|Your result/.test(document.body.innerText), null, { timeout: 20000 })
  await snap('being-checked')
  await page.waitForFunction(() => /Review your answers/.test(document.body.innerText), null, { timeout: 180000 })
  const marking = ((Date.now() - t0) / 1000).toFixed(1)
  await settle()
  return marking
}

async function readFeedback() {
  const text = await mainText()
  const m = text.match(/(\d+) of (\d+) key points detected, (\d+) uncertain, (\d+) not detected/)
  const detected = [...text.matchAll(/Detected \| ([^|]+)\|/g)].map((x) => x[1].trim())
  return { summary: m ? m[0] : 'no concept line', detected }
}

await step('01 sign in as student1', async () => {
  await login('student1@example.test')
  await snap('home')
  return (await mainText()).slice(0, 80)
})

await step('02 start a Pakistan Affairs practice set (Freedom movement)', async () => startPractice())

await step('03 answer the four questions (first, thin written answer)', async () => answerAll(FIRST_ANSWER))

let attempt1
await step('04 submit and wait for the checked result', async () => {
  const marking = await submitAndWait()
  attempt1 = page.url()
  await snap('result-top')
  return `submit to result ${marking} s`
})

await step('05 read the written-answer feedback', async () => {
  const f = await readFeedback()
  const heading = page.getByText('Advisory concept feedback')
  await heading.scrollIntoViewIfNeeded()
  await snap('written-feedback-concept-evidence')
  const show = page.getByText('Show in my answer').first()
  if (await show.count()) { await show.click(); await page.waitForTimeout(400); await snap('show-in-my-answer') }
  for (const tab of ['How this was assessed', 'Writing check']) {
    await page.getByRole('tab', { name: tab }).click().catch(() => page.getByText(tab, { exact: true }).click())
    await page.waitForTimeout(300)
    await snap(`tab-${tab.toLowerCase().replace(/ /g, '-')}`)
  }
  await snap('result-full', true)
  return `${f.summary}; detected: ${f.detected.join(' / ')}`
})

await step('06 progress and study-next after the first attempt', async () => {
  await page.goto(`${BASE}/progress`); await settle(); await snap('progress-after-1', true)
  const next = (await mainText()).match(/Your next step \| ([^|]+\|[^|]+\|[^|]+)/)
  await page.goto(`${BASE}/recommendations`); await settle(); await snap('study-next-after-1', true)
  return next ? next[1] : ''
})

await step('07 open the Freedom movement notes from the library and save one', async () => {
  await page.goto(`${BASE}/study`); await settle()
  await page.getByText('Pakistan Affairs').first().click(); await settle()
  await page.getByText('Freedom movement').first().click(); await settle()
  await snap('library-freedom-movement', true)
  await page.locator('main a', { hasText: 'Model answer: the Lahore Resolution' }).first().click()
  await settle(); await snap('note-opened')
  const noteText = (await mainText()).split('Approved')[1]?.slice(0, 140) ?? ''
  await page.goBack(); await settle()
  await page.getByRole('button', { name: /^Bookmark:/ }).first().click(); await page.waitForTimeout(700)
  await snap('library-note-saved')
  await page.goto(`${BASE}/study/bookmarks`); await settle(); await snap('bookmarks')
  return `note text: ${noteText.trim()}`
})

await step('08 practise again with a fuller answer', async () => {
  await startPractice()
  return answerAll(SECOND_ANSWER)
})

await step('09 submit second attempt, read the new feedback', async () => {
  const marking = await submitAndWait()
  const f = await readFeedback()
  await snap('result2-top')
  await page.getByText('Advisory concept feedback').scrollIntoViewIfNeeded()
  await snap('result2-written-feedback')
  return `submit to result ${marking} s; ${f.summary}; detected: ${f.detected.join(' / ')}`
})

await step('10 progress after two attempts', async () => {
  await page.goto(`${BASE}/progress`); await settle(); await snap('progress-after-2', true)
  const t = await mainText()
  return (t.match(/Pakistan Affairs \| \d+ of \d+ questions attempted/) ?? [''])[0]
})

await step('11 assistant: a question the notes cover', async () => {
  await page.goto(`${BASE}/assistant`); await settle()
  const sels = await page.$$('select')
  await sels[0].selectOption({ label: 'Pakistan Affairs' }); await page.waitForTimeout(500)
  await sels[1].selectOption({ label: 'Freedom movement' })
  await page.fill('textarea', 'Why was the Lahore Resolution important?')
  const t0 = Date.now()
  await page.click('button:has-text("Ask")')
  await page.waitForFunction(() => !/Searching…/.test(document.body.innerText) && /Retrieved guidance|No approved|could not/i.test(document.body.innerText), null, { timeout: 60000 })
  await snap('assistant-answer', true)
  return `answer in ${((Date.now() - t0) / 1000).toFixed(1)} s: ${(await mainText()).split('Retrieved guidance')[1]?.slice(0, 220) ?? ''}`
})

await step('12 assistant: a question the notes do not cover', async () => {
  await page.fill('textarea', 'What was the GDP of Brazil in 2019?')
  const t0 = Date.now()
  await page.click('button:has-text("Ask")')
  await page.waitForTimeout(1500)
  await page.waitForFunction(() => !/Searching…/.test(document.body.innerText), null, { timeout: 60000 })
  await snap('assistant-no-match', true)
  return `in ${((Date.now() - t0) / 1000).toFixed(1)} s: ${(await mainText()).split('Your question')[1]?.slice(0, 260) ?? ''}`
})

await step('13 sign out', async () => {
  await page.click('text=Log out'); await page.waitForTimeout(800)
  return page.url()
})

await browser.close()
const summary = { when: new Date().toISOString(), steps, problems, clientErrorResponses: notes, firstAttempt: attempt1 ? 'recorded' : 'none' }
fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(summary, null, 2))
console.log(`\n${steps.filter((s) => !s.ok).length} failed step(s), ${problems.length} browser/server problem(s). Saved to ${OUT}`)
