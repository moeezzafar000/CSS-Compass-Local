# A1.12 evidence: late saves (issue 42) and close decimals (issue 44)

Two stacked pull requests, built from `feat/M05-comparison-tools` (A1.11, PR 54). All data is synthetic test
data in throwaway databases (`css_compass_a112_test`, `css_compass_a112b_test`); nothing was imported.

## A1.12a: refuse saves after the deadline (M03, issue 42)

Branch `fix/M03-refuse-late-saves`. SRS rules followed: FR-015 acceptance ("after expiry the last
server-acknowledged answers are frozen and late writes return 409"), BR-06 ("server time governs deadlines"),
Algorithm 5.1 step 04 (save matches `deadline > now`), UC exception "a save after deadline returns 409", FT-17.

Before: the server took saves up to 10 s after the deadline (`attempt_timer.GRACE`), and a mock paper's Part I took
them 10 s after it closed.

After:

- `repositories/attempts.save_response` matches `deadline $gt now` in the conditional update itself, so the deadline
  instant is closed and no check-then-write race can let a late save in.
- Reads, saves and the sweep close an attempt from its deadline on (`now >= deadline`); `submitted_at` is still the
  deadline and `submission_reason` is `DEADLINE`.
- Part I of a mock paper takes saves only while `closes_at > now` (`SECTION_CLOSED` from then on).
- The A1.1 behaviour is kept: an answer the server acknowledged before the deadline is the one frozen, and the
  time-up dialog still reads the attempt from the server and lists every answer that never reached it.
- Quiz screen: from 10 s left (attempt or Part I) every change is sent at once with no typing pause, and anything
  waiting is pushed, so network delay is absorbed before the deadline instead of after it.

| File | What it shows |
|------|---------------|
| `before-fix-late-saves.txt` | The 5 new backend tests on the old code: 5 failed (save 1 s late kept; save at the deadline instant kept; sweep at the deadline did nothing; Part I took a save at and after its closing time). |
| `before-fix-last-seconds-frontend.txt` | The new "sends typing at once in the last seconds" test on the old Quiz: failed. |

New tests: `backend/tests/test_attempts_answers.py` (save 2 s early kept; 1 s late refused and frozen as DEADLINE;
an earlier acknowledged answer survives a refused late save; the conditional update refuses at the deadline instant
and accepts 1 ms before; the sweep closes from the deadline on), `backend/tests/unit/test_mock_papers.py` (Part I at,
1 s and 10 s after `closes_at`), `frontend/src/features/practice/unsavedAnswers.test.tsx` (last-seconds save without
the typing pause; the typing pause is kept with time left; a device clock one hour ahead does not change the
countdown, FT-17).

Results on this branch (MongoDB 6.0.4, macOS): backend `uv run ruff check .`, `uv run ruff format --check .`,
`uv run pytest -q`: 1211 passed, 24 skipped (the skipped tests need the optional `semantic` model group, which CI
does not install either) in 26 min. Frontend `npm run lint`, `npx prettier --check .`, `npm test`: 327 passed;
`npm run build` succeeds. Not run on MongoDB 8.0 (not installed on this Mac).

## A1.12b: close decimals within a declared tolerance (M09, M10, issue 44)

Branch `fix/M09-numeric-tolerance`, on top of A1.12a. SRS rules followed: FR-049 ("approved accepted variants or
numeric tolerance rules"), Table 116 ("approved variants or explicit tolerance"), Algorithm 5.7 step 03 ("apply the
declared tolerance; invalid persisted input returns an item-level error"). Plan: "declared numeric tolerances".
Decision D21.

Before: a SHORT key had only `accepted_answers`, so "3.14" against "3.1416" was 0 and the author could not allow it.

After:

- `ShortKey.tolerance`: optional absolute number, > 0, finite, a JSON number (a string or `true` is 422). Refused
  (422) unless at least one accepted answer is one plain number, and unless it is smaller than every non-zero numeric
  answer, so 0 can never count as right. Same rules in API-29/46, the M10 question form (checked before sending)
  and the import. Stored only when declared, so exact keys keep their earlier shape.
- Grading (rule `short-r3`, engine `m09-2026-12-27b`): a single number with `|answer - accepted| <= tolerance` gets
  the full mark (boundary included, Decimal arithmetic); outside it 0 with "Not within the declared tolerance";
  any answer that is not one number ("about 3.14", "3.14 cm", "22/7", "not 3.1416") still goes to review (null),
  never 0. No tolerance declared: exact, unchanged ("3.14" for "3.1416" is still 0). A stored tolerance that is not
  a positive finite number is an `ERROR` item with a null mark; the other questions are still marked.
- The tolerance is frozen in the attempt snapshot (a later edit does not change a started attempt) and returned as
  `ResultItem.tolerance` (additive); the results screen shows "3.1416 (a number within ± 0.01 also counts)".
- Not built (D21): relative tolerance, units, and the save-time numeric syntax check of step 03.

| File | What it shows |
|------|---------------|
| `before-fix-tolerance-backend.txt` | The new backend tests on the old code: 21 failed, 16 passed. The 16 that passed check behaviour that must not change or was already refused: exact comparison without a tolerance, a blank answer is 0, a non-number goes to review, and the 422 cases (the old schema refused any `tolerance` field). |

Results on this branch (A1.12a + A1.12b, MongoDB 6.0.4, macOS): backend `uv run ruff check .`,
`uv run ruff format --check .`, `uv run pytest -q`: 1248 passed, 24 skipped (optional semantic group not installed,
as in CI) in 25 min. Frontend `npm run lint`, `npx prettier --check .`, `npm test`: 329 passed; `npm run build`
succeeds. Not run on MongoDB 8.0.
