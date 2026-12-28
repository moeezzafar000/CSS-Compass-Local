# A1.14 evidence: an optional explanation on MCQs (M03, M10, M11)

Branch `feat/M03-mcq-explanations`, built on `feat/M11-backup-restore` (A1.13, PR 57, top of the stack 51 to 57).
Requirement touched: FR-012 ("pre-submit API responses contain no key or rationale"). Decision D23.
All data is synthetic. Every database was a throwaway `css_compass_a114*`; `css_compass` and every other database
on this Mac were not read or changed. The 120 drafted MCQs and their review sheet were **not opened or imported**.

## What changed

| Where | Change |
|-------|--------|
| `schemas/questions.py` | `McqKey` gains optional `explanation` (text, 1 to 2,000 characters after trimming). A model serializer leaves it out when absent, so an old MCQ key is still exactly `{option_id}`. Only an MCQ key takes it (SHORT and written keys still refuse unknown fields). |
| `schemas/results.py`, `services/results.py` | `ResultItem.explanation`, read from the frozen snapshot's key, MCQ only, null when none was written. Sent only by API-18 for a marked attempt, beside `correct_option_id`. |
| Versioning, snapshots | No code change was needed: the explanation lives in `key`, so a revision copies it (or drops it when the client sends a key without it), and every snapshot already copies the whole key. |
| M10 admin | MCQ form: "Explanation (optional)" with a hint that students see it only after marking; the read view shows it, or "None written." |
| M03 student | The marked results show "Explanation:" under the options of an MCQ that has one; nothing when it has none. |
| M11 import | `explanation` is an allowed field of `questions_mcq.json` items and is checked by the same schema as the API; it is refused on any other question type. Two placeholder MCQs carry a "[Placeholder]" text. `docs/modules/M11.md` says how the drafted explanation sheet (columns `key`, `explanation`) is joined, after review. |

## Checks

| Check | Result |
|-------|--------|
| `tests/test_mcq_explanations.py` (17 tests) | pass. Create, admin read, absent field keeps the exact old key, blank / spaces / over-long / wrong-type values give 422 and store nothing, trimming, the 2,000-character limit, only MCQs take one, revising keeps / changes / removes it and earlier versions never change, a wrong option id still fails. |
| No leak before closure | The same test file starts an attempt on an MCQ whose explanation is a known sentence, then walks **every key name and string** of the start body, the attempt read, the response save, `/results` while open, `/results` after submit and the history list, with the attempt open and again after submit. None contains `explanation`, `key`, `correct_option_id` or the sentence. |
| Frozen with the attempt | An attempt started before the question was edited still shows the old explanation; an edit afterwards does not change it. |
| Old data | A snapshot with no explanation, an MCQ without one and a SHORT question all give `explanation: null`; a stray `explanation` on a SHORT key is never shown. |
| Import (`tests/test_seed_safety.py`, 9 new tests) | A written explanation reaches `key.explanation` and every other key keeps its exact shape; `null` equals absent; blank, spaces, over 2,000 characters and a number name the file and key; an explanation on SHORT or descriptive questions is refused as an unknown field; adding one to an untouched draft updates it, adding one to an approved question is a conflict and writes nothing. |
| Frontend (`questions.test.tsx` 5 new, `practice.test.tsx` 1 new) | create with explanation (trimmed), blank or spaces sends none, over 2,000 refused before sending, read view and "None written", revising keeps and changes it, marked results show it for one question and not for the other. |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |
| `uv run pytest -q` on MongoDB 6.0.4 | **1315 passed, 24 skipped** (the optional semantic model group is not installed, as in CI). Before this task: 1289 passed, 24 skipped. |
| `npm run lint`, `npx prettier --check .`, `npm test`, `npm run build` | clean; **336 passed** (330 before) |

## Limits

- Not run on MongoDB 8.0 or Windows. No real-browser run of the new field (the screens are covered by Vitest).
- Plain text only: no Markdown, no images. A written explanation is not checked for correctness by any code.
- Only MCQs. SHORT answers show their accepted answers and written questions their model answer, as before.
- Admin approval is unchanged: the explanation is reviewed together with the question it belongs to.
- The contracts doc (API-29, API-45, API-18) does not list `key.explanation` / `ResultItem.explanation` yet.
