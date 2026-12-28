# A1.18 evidence: mock paper subtotals (FR-052)

Branch `feat/M09-mock-subtotals`, from `feat/M02-search-note-text` (A1.17, PR 61, top of the stack 51 to 61; none merged when
this was built). Requirements: FR-052 (and FR-016). Decision D27. Module: M09 (paper results), with the M03 results screen.

## The problem

FR-052 asks that "any pending writing mark suppresses the overall total; provisional scored subtotal states its denominator".
The audit found two defects:

1. No provisional subtotal with its denominator existed. A mixed paper showed only per-part marks and "Not fully marked".
2. A blank mixed mock showed "no total" in one place and 0.0 in another. Reproduced on the branch base with the new test
   `test_blank_mock_has_no_total_in_either_place`: `GET /attempts/{id}/results` gave `overall_mark: null`
   (COMPLETED_PARTIAL) while `GET /attempts/{id}/paper-results` gave `total_mark: 0.0` (`assert 0.0 is None`). Cause: a part
   was totalled from its answered questions only, so a blank compulsory writing question (mark null, "Not answered") was
   skipped and the part scored a real-looking 0.

## What changed

- `app/services/mock_subtotals.py` (new): the arithmetic and wording. For each part, counted questions with a mark add to
  `marked_mark` / `marked_max`; counted questions without a mark add to `unmarked` / `unmarked_max`. A part that offers more
  than it counts has a shortfall worth the part's marks beyond the counted ones: objective parts treat it as a real 0 inside
  the denominator, parts with writing treat it as unmarked.
- `app/services/mock_papers.py`: `paper_results` uses it. A part or the paper has a total only when nothing that counts is
  unmarked. New `subtotal` with `summary`, for example `8/10 objective marks · writing unmarked`.
- `app/schemas/mock_papers.py` (additive only): `PaperQuestionResult.type`; `PaperSectionResult.marked_mark`, `marked_max`,
  `unmarked`, `unmarked_max`; `PaperResults.subtotal` (`PaperSubtotal`: `mark`, `max_mark`, `unmarked_questions`,
  `unmarked_max`, `summary`). Nothing is stored; no collection, index or dependency changed. API-18 (`overall_mark`) is
  unchanged.
- Frontend `PaperScore`: each part shows "1 / 3 marked, 1 unmarked" instead of "Not fully marked"; a "So far:" line shows the
  summary while there is no total; the note under the table says a blank multiple-choice or short question scores 0 and
  writing without a mark is unmarked, never 0.

## Zero versus null (the rule the plan asks to test)

| Case | In the subtotal |
|------|-----------------|
| MCQ or short question skipped (compulsory) | real 0, counted in the denominator |
| Optional objective question not chosen (part counts fewer than it offers) | real 0 in the denominator |
| Writing answer with no mark (answered, or blank) | unmarked, not added, not a 0 |
| Writing question not chosen in a part that has writing | unmarked |
| Short answer held for review (A1.2), written answer whose model failed (A1.10) | unmarked |

## Checks

- `tests/test_mock_subtotals.py` (8 pure tests): wording, denominators, shortfall for objective and for writing, optional
  unanswered questions left out, "marks so far" when a marked answer is not objective.
- `tests/test_mock_papers.py` (6 new API tests, MongoDB 6.0.4): subtotal with denominator on a mixed paper (`6/8 objective
  marks · writing unmarked`), skipped MCQ is a real 0 while unmarked writing is null, blank mixed mock has no total in either
  place, fully objective paper has a total equal to its subtotal, nothing before marking, short answer held for review.
  Two of them failed before the change.
- `frontend/src/features/practice/mockPaper.test.tsx`: subtotal line and per-part wording; a blank mixed paper shows "0 / 2"
  for the objective part, "No total (out of 12)" and no "0 / 12".
- Full backend suite on MongoDB 6.0.4: 1409 passed and 24 skipped in 35 min; the 24 skipped tests need the optional `semantic` and `experiments` dependency groups, which were not installed for that run, so they were run again with the groups installed (`tests/test_m05_compare.py`, `test_semantic_minilm.py`, `test_assistant_minilm.py`, `test_retrieval_minilm.py`: 49 passed). So all 1433 tests pass. Ruff check and format clean. Frontend `npm run lint`,
  `npx prettier --check .`, `npm test` (346 passed) and `npm run build` clean.

## Not checked, and one known gap

- MongoDB 8.0 and Windows were not run (only 6.0.4 is installed on this Mac). The change reads existing documents and
  stores nothing, so no database feature is involved.
- No real browser run. The screen is covered by Vitest with the server answers mocked.
- **Known gap, not changed:** the attempt's own `overall_mark` (API-18) is null while any item of the attempt has no mark,
  including a written question the student did not choose in an optional part. A paper whose chosen answers are all marked
  but which also offers an unchosen writing question therefore shows a paper total here while the attempt result says "No
  total yet". This is the opposite of the audited defect (a number is shown, never an invented one) and only appears in
  mixed optional parts. Fixing it means changing how M09 summarises a mock attempt (`assessment_rules.summarise`), which is
  outside this task; it is listed in `docs/PROGRESS.md` for Ahmed.
