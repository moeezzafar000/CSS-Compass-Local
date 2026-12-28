# A1.5 evidence: past-paper data integrity

Branch `fix/M06-past-paper-data-integrity`, from `develop` at `57ef97e` (A1.4 merged as #47).
Requirements: FR-031 (primary), FR-007, FR-032 (in part), FR-055 (in part); tests UT-08, FT-08 (inventory part), BRT-07.
Decision D14. Module notes `docs/modules/M06.md`. Proposal not built `docs/proposals/SP-01-tag-only-past-paper-records.md`.
All data is synthetic (the seed's placeholder set, or made up inside the tests). Every run used a throwaway database
(`css_compass_a15_test`, `css_compass_a15full_test`, `css_compass_a15final_test`, `css_compass_a15before_test`,
`css_compass_a15_demo`), never `css_compass`. Nothing real was imported.

| File | What it shows |
|------|---------------|
| `before-fix-backend.txt` | The new backend tests run against the **unfixed** `develop` (`57ef97e`) in a scratch worktree: 62 of 89 fail, 27 pass (the filters and guards that already worked). The first failure is the audited defect itself: the revised version has no `past_paper`. |
| `before-fix-frontend.txt` | The new screen tests against the unfixed screens: 11 fail (no past-paper fields, no year rule for a paper, no topic filter, no inventory box). |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4. |
| `frontend-after.txt` | Lint, format check, type check, all Vitest tests (298) and the production build. |
| `browser-verification.txt` | The real API and Vite dev server in the Browser pane: edit, save, submit, approve, trends after, topic filter and empty result. |
| `browser-*.jpg` | Screenshots from that check. |

## Root cause

`revise` (API-46) built the next version from a fixed list of fields (`_editable_fields`). `past_paper` was not on it,
the request schema did not accept it, and the create route could not set it either (only the import wrote it). So any
edit wrote a version with no year, and the trends read, which counts only published questions with a year, lost the
question: the audit saw 4 questions become 3.

## What changed

1. **Metadata is part of the question.** `past_paper {year, question_no}` is accepted by API-29 and API-46, returned by
   API-44 and API-45, carried into every revision and checked by one schema (whole numbers; year 1950 to 2100, number
   1 to 99). The import now builds the block through the same schema.
2. **Validation and duplicates.** A past-paper question must name a real subject, topics of that subject and a real
   source (422), may not share a subject, year and number with another live question (409
   `DUPLICATE_PAST_PAPER_QUESTION`), and cannot lose its block through a revision (422; withdraw instead). A past-paper
   resource (M02) must have a year.
3. **Screens.** The question form has the two fields, prefilled on revision, with the same ranges; the list and read
   view show the paper. The past-papers page has a topic filter. The trends page shows what was counted per paper, the
   years with no paper, the limits of the counts and the year and number behind each topic.
4. **Inventory (API-22).** Additive fields `papers`, `missing_years`, `limitations`, `items[].questions`. Two published
   versions of one question count once. The ranking is unchanged.
5. **Documented, not built.** Dataset readiness, analysis-only tagging and a paper inventory record: `docs/modules/M06.md`
   and SP-01.

## Limits that remain

- FR-031 stays **Partial**. The system cannot record that a paper is unavailable, why, or how many questions the real
  paper had; completeness is "gaps between recorded years" plus the per-paper count. There is no real inventory.
- Tag-only records (year, number, topics, no rubric) are still refused. They also cannot be allowed without first keeping
  them out of student practice and mock papers (a published question of a subject is in those pools). SP-01 has the
  options; nothing was built.
- Import safety is still the separate planned task: repeated keys overwrite silently, two records with the same
  subject, year and number or a topic of another subject are not caught on import (they are caught by the API).
- The duplicate check is application-level (no unique index, because versions of one question share the numbers and
  approval withdraws the old version in a second write), so two admins saving the same number in the same instant could
  both succeed. Rare, admin-only, and visible on the list.
- Catalogue checks (real subject, topic, source) apply to past-paper questions only; other questions are still
  format-checked only.
- A past-paper question cannot be turned back into an ordinary one by a revision.
- Old past-paper questions that were imported without a number show "number not recorded" and the trends list them
  with no number; the next edit must supply both fields.
- The ranking formula (FR-033, 0.6667 against 0.6848) and the below-five-papers rule are untouched on purpose.
- MongoDB 8.0 was not run (not installed on this Mac). The new queries use `$type`, `$in`, `$ne` and dotted fields,
  all valid on 6.0. The browser check was driven by hand, not by a Playwright script.
