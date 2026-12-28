# A1.1 evidence: keep and resend unsaved answers

Branch `fix/M03-unsaved-answers`, from `develop` at `5560309`. Code commit `6ab6781`.

| File | What it shows |
|------|---------------|
| `before-fix.txt` | The four regression tests run against `develop` **before** the fix. All four fail: a dropped save submitted 2 of 3 answers, a lost reply submitted 1 of 3, an unsaveable answer could still be submitted, and moving on waited for a hung save. These match the two failures in the A0 audit. |
| `frontend-after.txt` | Lint, format check, all 218 Vitest tests, build, and the new tests by name, **after** the fix. |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4 (a separate test database, not `css_compass`). |
| `browser-unsaved-banner.jpg` | The real app in a browser, answer typed while the network was down: header "1 answer not saved", banner, palette mark `1!`, answer still in the box. |

## Real-browser check (manual, 26 Dec 2026)

Real FastAPI backend on MongoDB 6.0.4 with the seed data (a throwaway database, dropped afterwards), real Vite
frontend, logged in as a seeded demo student, in the Claude desktop app's browser pane. A small script wrapped
`window.fetch` to make `PUT .../responses/...` fail on demand. This is a manual check; the script is not a
committed test, and the automated tests above are the repeatable evidence.

1. **Dropped save.** Network "down", typed an answer to question 1. Header showed "1 answer not saved", the
   palette marked it, and Review and submit opened "Some answers are not saved yet" with no Submit button.
   Network "back", pressed Retry saving now. The dialog became "Submit your answers?" and `GET /attempts/{id}`
   returned the typed text with revision 1.
2. **Lost reply.** The wrapper let the real server store question 2's answer, then threw away the reply. With no
   further action the screen retried after about a second, read the 409, recognised its own answer and showed
   "Saved at ...". `GET /attempts/{id}` returned both answers with revision 2, and the screen never showed an error.

Not exercised in a real browser (covered only by the automated tests): conflict between two tabs, time running
out with an unsaved answer, mock-paper hand-in.
