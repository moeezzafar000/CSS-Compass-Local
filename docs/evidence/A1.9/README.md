# A1.9 evidence: connect the learning flow

Branch `feat/M04-learning-flow`, from `fix/M11-import-safety` at `1e88b3b` (A1.8, PR 51, not merged when this was built).
Requirements: FR-004, FR-022, FR-070, FR-074, FR-075 (FR-064 and everything else untouched). Decision D18.
Module notes: `docs/modules/M01.md` (subject progress), `docs/modules/M04.md` section 14, `docs/modules/M12.md` section 14.
All data is synthetic: the placeholder fixtures, and made-up rows inside the tests. Nothing real was imported.
Every database used was a throwaway one (`css_compass_a19_demo` for the browser run, dropped; `css_compass_a19_test` for pytest).

## Audited defects (rechecked on the branch base)

1. FR-004: opens and attempts were stored, but no API or screen showed them per subject.
2. FR-022: recommendation cards had no link to the note or to practice, only "Not now".
3. FR-070: the progress page showed no next action and no link.
4. FR-074: the subject page only linked to the lectures page; topic pages listed no lectures.
5. FR-075: the lecture page showed no related notes or practice.
6. Found while building: a student's weakest topic was skipped in silence by API-20 when it had no published resource,
   so a next-step card built on API-20 alone would have pointed away from the real weakness.

## What changed

- `GET /me/subject-progress` (students): per compulsory subject, distinct questions attempted and resources opened, each out of
  what is published now. `GET /me/next-action` (students): the next step with its data, or an explicit no-resource state.
  `GET /lectures/{id}/related`: up to five approved notes sharing subject and topic, and a practice hint with its question count.
  API-20 gained `topic_name` and `subject_name`; nothing was removed. No new collection, no new index, no new dependency.
- Progress page: "Your next step" and "By subject" cards above the existing charts. Recommendation cards: links to the note or
  lecture, and to practice for the topic. Topic page and subject page: list of published lectures with "Watch on YouTube".
  Lecture page: "Keep learning" panel. The lecture page records one OPENED per visit.
- Decision D18 and the tracker rows were updated in the same change.

## Checks

- Backend on MongoDB 6.0.4: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`: 1201 passed and 23 skipped (MiniLM tests, model not
  installed). 28 new tests in `tests/test_learning_flow.py`. MongoDB 8.0 not run (not installed on this Mac); CI runs 6.0.
- Frontend: `npm run lint`, `npx prettier --check src`, `npm run build`, `npx vitest run` (323 tests, 24 new).
- The "records one OPENED, not two" test was checked by removing the fix: it fails without it.

## Real-browser journey (throwaway database, placeholder content)

Seeded with `scripts.seed --reset --confirm-reset css_compass_a19_demo --publish` (placeholder set), API and Vite dev server
started by hand, driven in the in-app browser. One placeholder lecture link was changed to a `youtube.com/watch?v=` address in
the throwaway database so the YouTube link path could be seen; the other four placeholder lectures are not YouTube links.

| Step | What the screen showed |
|------|------------------------|
| student1 `/progress`, nothing done yet | "Your next step: English (Essay) · Argumentative essays", labelled "Starting suggestion", with "Open material" and "Practise this topic (2 questions)". By subject: "0 of 9 questions attempted", "0 of 2 resources opened" and so on for the six subjects. |
| student1 opens a Pakistan Affairs note, answers one MCQ of a three-question practice set and hands it in | Pakistan Affairs: "1 of 12 questions attempted" (the database holds exactly one non-blank answer) and "1 of 6 resources opened" (one OPENED event). The two unanswered questions were not counted. |
| student1 `/recommendations` | Every card links the note or lecture (`/study/materials/..`, `/lectures/..`) and practice (`/practice?subject=..&topic=..`) and names the subject and topic. |
| Topic page "Freedom movement" | "Lectures for this topic": the lecture, a link to `/lectures/..`, and "Watch on YouTube" to the original address (new tab, `noopener noreferrer`). |
| Topic page "Foreign policy" (no resources) | "No approved lectures here yet." and "0 results from approved material only". |
| Lecture page with a note on the same topic | "Notes on the same topics: Timeline of the freedom movement" and "Practise these topics (4 questions)". |
| Lecture page whose topic has no note | "No approved notes share this lecture's topics yet." and "Practise these topics (5 questions)". |
| student1 after opening two lectures | Pakistan Affairs "3 of 6 resources opened". |
| student2 (separate account) `/progress` | "0 of 12 questions attempted", "0 of 6 resources opened": none of student1's history is visible. |
| student2 given marked weak answers on "Foreign policy" in the throwaway database | "Your next step: Pakistan Affairs · Foreign policy", the data (3 questions, smoothed score 20%), "No approved study material for this topic yet", "Meanwhile, you could read [Placeholder] Pakistan Affairs reading list (Ideology of Pakistan)" and "Practise this topic (2 questions)". |

Screenshots were not saved (the in-app browser returns them inline only), so the table above records the text read from the page.

## Limits

- All lecture links in the current fixtures are placeholders; the 12 real links in the data pack have not been checked or imported.
- A note page does not yet list related lectures (FR-075 stays Partial). FR-074 stays Partial for the same data reason.
- Only compulsory subjects are shown in the counts; optional subjects on the profile are free text, not subject records.
- "Attempted" means answered in a handed-in attempt; an unsubmitted attempt does not count.
- The next step uses the rule M04-R1 unchanged. FR-064 (storing recommendation reasons) is not done here.
- Not run: MongoDB 8.0, a phone-sized browser, a screen reader.
