# A1.4 evidence: writing word limits and blank submissions

Branch `fix/M03-writing-limits-blank-submissions`, from `develop` at `3341473` (A1.3 merged as #46).
Code commit `d1d2526`. Requirements: FR-013, FR-023 (tests FT-20, FT-06 unchanged). Decision D13.
All data is synthetic. Every run used a throwaway database (`css_compass_a14_test`, `css_compass_a14full_test`,
`css_compass_a14_demo`), never `css_compass`.

| File | What it shows |
|------|---------------|
| `before-fix-backend.txt` | The new API tests against the **unfixed** code: 29 of 38 fail (no default limit for questions without a `word_limit`, a stored limit above the maximum accepted, no `marking_mode`, no blank-submission rule, the effective limit not shown). The unit tests for the new rules module cannot import. |
| `before-fix-frontend.txt` | The new screen tests against the unfixed screen: 14 of 23 fail (no over-limit message, no marking note, a blank practice set could be submitted, no skipped wording for a mock paper). |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4: 1022 passed, 23 skipped (MiniLM). |
| `frontend-after.txt` | Lint, format check, type check, all Vitest tests (287) and the production build. |
| `browser-verification.txt` | A real API process and the Vite dev server in the Browser pane: counters, defaults, boundaries 400/401, 500/501, 600/601, 3,000/3,001, reopen, submit, blank submit, mock paper. |

## What changed

1. **One word count.** `backend/app/services/writing_rules.py` and `frontend/src/features/practice/wordCount.ts`
   both count runs of non-whitespace characters with the same whitespace list (a JavaScript `\s`). The old
   `str.split()` differed on a few control characters and on U+FEFF. `data/fixtures/word_count_cases.json` holds 32
   hand-counted strings; the pytest and Vitest suites both read it.
2. **Limits.** The server enforces 600 (descriptive, analytical), 3,000 (essay), 500 (précis) whatever the question
   stores; the stricter of that and the question's own limit wins. The start and reopen responses carry the limit
   that is enforced, so the screen and server cannot disagree. The snapshot still holds the question's own value.
3. **Blank practice submissions.** `POST .../submit` on a TOPIC or QUESTION_BANK attempt with no answer is 422
   `blank_submission`. The test is part of the conditional freeze update. A mock paper can be handed in with every
   question skipped; the deadline close is never refused.
4. **Screen.** Live count against the limit, an over-limit message that keeps the text and says it is not saved, a
   "how this is marked" line per question, an explicit message when nothing is answered, "skipped" wording on a paper.
5. **Marks and results.** The writing check and the results feedback now count words the same way and report the
   enforced limit (so a limit-less descriptive shows "of 600").

## Limits that remain

- Comprehension and constrained short answers have only the question's own limit (SRS names no maximum for them);
  every answer is also capped at 30,000 characters. Roughly 3,000 words of very long words can hit the character cap
  first; the screen then says the answer is too long (tested on the server).
- Admin question creation still accepts a descriptive `word_limit` up to 3,000. It is harmless (the attempt applies
  the maximum) but the M10 form does not warn. Not changed (M10 is out of scope).
- The browser check drove the real screens and server but was not an automated Playwright test. A mock paper was
  opened and its review dialog read, not worked through with the Part I timer.
- A word is a run of non-whitespace, so a lone dash or bullet counts as a word, and a word glued with an em dash
  counts as one. This matches the server and is the usual word-processor behaviour, but it is not linguistic.
- MongoDB 8.0 was not run (not installed on this Mac). The new query is `$elemMatch` with `$or` and `$ne`, valid on 6.0.
- Whether a blank save should be refused too is an interpretation (D13): it would remove the only way to clear a draft.
