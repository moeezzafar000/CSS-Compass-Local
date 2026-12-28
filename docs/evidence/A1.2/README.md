# A1.2 evidence: unmatched short answers go to review, not 0

Branch `fix/M09-short-answers-to-review`, from `develop` at `c4ad7b7` (A1.1 merged as #43). Code commit `454ce7e`.

| File | What it shows |
|------|---------------|
| `before-fix-backend.txt` | The new backend tests run against the **unfixed** marking code. 22 fail. 13 of them are the "go to review" cases, including the A0 audit's "M. A. Jinnah" against "Muhammad Ali Jinnah", which scored 0. 3 are negation cases that scored 0. The API test through the worker got `COMPLETED` with a 0 instead of `COMPLETED_PARTIAL`. The 5 numeric-miss cases already gave 0 and fail only on the new feedback text ("Not an accepted value."). |
| `before-fix-frontend.txt` | The new results-screen test fails before the fix: there was no "Needs review" label, and the accepted answers were never shown for a short answer. |
| `frontend-after.txt` | Lint, format check, all Vitest tests and the build **after** the fix. |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4 after the fix (a separate test database, not `css_compass`). |

## Rule after the fix (`short-r2`, decision D10)

| Answer to a SHORT question | Mark | Status |
|---|---|---|
| Equals an accepted variant after normalisation (case, punctuation, a leading article, "1,000" = "1000") | full | `MARKED` |
| Blank, or punctuation only | 0 | `MARKED` ("Not answered.") |
| A single number that equals no numeric variant, when the key has one ("1948" for "1947") | 0 | `MARKED` ("Not an accepted value.") |
| Anything else: initials, spelling variants, synonyms, another correct name, corrected sentences, idioms, a number with a unit, in words or as a fraction, any negation difference | null | `NEEDS_REVIEW` |

All synthetic test strings; no student answers.
