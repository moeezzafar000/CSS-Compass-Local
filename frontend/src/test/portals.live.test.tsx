/** Opt-in integration test against the running pilot. Never use production accounts. */
import { readFileSync } from 'node:fs'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { it, expect, vi } from 'vitest'
import { setCsrfToken } from '@/api/client'
import { renderApp } from './renderApp'

const origin =
  import.meta.env.VITE_ASPIRANT_ISOLATED === '1' ? 'http://127.0.0.1:5196' : 'http://127.0.0.1:5189'
const student = [
  '/',
  '/study',
  '/study/search',
  '/study/past-papers',
  '/study/syllabus',
  '/study/books',
  '/study/bookmarks',
  '/current-affairs',
  '/lectures',
  '/progress',
  '/trends',
  '/recommendations',
  '/recommendations/records',
  '/assistant',
  '/practice',
  '/practice/pilot',
  '/practice/writing',
  '/practice/history',
]
const staff = [
  'materials',
  'materials/new',
  'questions',
  'questions/new',
  'questions/generate',
  'rubrics',
  'rubrics/new',
  'catalogue',
  'paper-inventory',
  'current-affairs',
  'answer-reviews',
  'analytics',
  'users',
].map((s) => '/admin/' + s)
const nativeFetch = globalThis.fetch
it.skipIf(import.meta.env.MODE !== 'pilot-live')(
  'opens the student and admin routes via the pilot proxy',
  async () => {
    const accounts = readFileSync(
      import.meta.env.VITE_ASPIRANT_ISOLATED === '1'
        ? '../runtime/qa/storage/pilot-accounts.txt'
        : '../backend/storage/pilot-accounts.txt',
      'utf8',
    )
      .trim()
      .split(/\r?\n/)
    const errors: string[] = []
    const visited = new Set<string>()
    for (const [index, routes] of [student, staff].entries()) {
      const [email, password] = accounts[index].split(' ')
      const login = await nativeFetch(origin + '/api/v1/auth/login', {
        method: 'POST',
        headers: { 'content-type': 'application/json', origin },
        body: JSON.stringify({ email, password }),
      })
      expect(login.status).toBe(200)
      const cookie = login.headers.get('set-cookie')!.split(';')[0]
      setCsrfToken((await login.json()).csrf_token)
      let pending = 0
      vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
        if (!path.startsWith('/api/v1/')) throw new Error('Unexpected request outside pilot')
        const headers = new Headers(init?.headers)
        headers.set('cookie', cookie)
        headers.set('origin', origin)
        pending++
        try {
          const response = await nativeFetch(origin + path, { ...init, headers })
          if (!response.ok) errors.push(path + ' ' + response.status)
          return response
        } finally {
          pending--
        }
      })
      try {
        const pages = index ? ['/admin', ...routes] : [...routes]
        if (import.meta.env.VITE_ALL_RESOURCES === '1') {
          for (let page = 1; ; page++) {
            const list = await (
              await fetch('/api/v1/materials?page=' + page + '&page_size=20')
            ).json()
            for (const item of list.items) {
              pages.push(
                index
                  ? '/admin/materials/' + item.id + '/edit'
                  : (item.type === 'VIDEO' ? '/lectures/' : '/study/materials/') + item.id,
              )
            }
            if (page * 20 >= list.total || !list.items.length) break
          }
        }
        if (!index) {
          const subjects = await (await fetch('/api/v1/subjects')).json()
          for (const subject of subjects.items) pages.push('/study/subjects/' + subject.id)
          for (const kind of ['PAPER', 'BOOK', 'ARTICLE', 'NOTE', 'VIDEO']) {
            const item = (await (await fetch('/api/v1/materials?type=' + kind)).json()).items[0]
            pages.push((kind === 'VIDEO' ? '/lectures/' : '/study/materials/') + item.id)
          }
        } else {
          for (const kind of ['materials', 'questions', 'rubrics']) {
            const item = (await (await fetch('/api/v1/admin/' + kind)).json()).items[0]
            pages.push(
              '/admin/' +
                kind +
                '/' +
                (item.version_id ?? item.id) +
                (kind === 'materials' ? '/edit' : ''),
            )
          }
        }
        for (const path of new Set(pages)) {
          const view = renderApp(path)
          await waitFor(
            () => {
              expect(document.querySelector('h1,h2')).toBeTruthy()
              expect(pending).toBe(0)
            },
            { timeout: 15000 },
          )
          await waitFor(() => expect(pending).toBe(0), { timeout: 15000 })
          const heading = document.querySelector('h1,h2')!.textContent
          console.log(path, heading)
          expect(heading).not.toMatch(/page not found|sign in|access denied/i)
          for (const link of Array.from(view.container.querySelectorAll('a'))) {
            const target = link.getAttribute('href')
            if (!target || target === '#' || !/^(\/|https:\/\/|#|mailto:)/.test(target))
              errors.push(path + ' invalid href ' + target)
            if (target) visited.add(target)
          }
          if (path === '/study/books') {
            const field = screen.getByRole('searchbox')
            fireEvent.change(field, { target: { value: 'Murphy' } })
            fireEvent.submit(field.closest('form')!)
            await screen.findByText(/English Grammar in Use/i, {}, { timeout: 10000 })
            fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
          }
          if (path === '/study/past-papers') {
            fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
            fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
          }
          await waitFor(() => expect(pending).toBe(0), { timeout: 15000 })
          cleanup()
        }
      } finally {
        cleanup()
        vi.unstubAllGlobals()
        setCsrfToken(null)
      }
    }
    console.log('Distinct link targets', visited.size)
    expect(errors).toEqual([])
  },
  900000,
)
