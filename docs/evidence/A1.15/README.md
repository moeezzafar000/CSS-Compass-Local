# A1.15 evidence: book author and chapters (M02, M10, M11)

Branch `feat/M02-book-details`, built on `feat/M03-mcq-explanations` (A1.14, PR 58, top of the stack 51 to 58).
Requirements: FR-009, FR-060, FR-062 (and FR-010 for the filters). Decision D24.
All data is synthetic. Every database was a throwaway `css_compass_a115*`; `css_compass` and every other database
on this Mac were not read or changed. The drafted book data was **not opened or imported**.

## What changed

| Where | Change |
|-------|--------|
| `schemas/resources.py` | `MaterialCreate` / `MaterialUpdate` gain optional `author` (1 to 200 characters after trimming) and `chapters` (1 to 60 items of `{title, pages?}`; an empty list is refused, `null` clears on update). `Chapter` is strict (no other field) and leaves `pages` out when not recorded. `ResourceCard.author`, `AdminMaterialDetail.chapters`. |
| `schemas/study.py`, `services/materials.py`, `services/resource_cards.py` | `MaterialDetail.chapters` (API-10) and `author` on every card (API-09, API-39, the lecture list, M04 recommendations); empty / null when nothing is recorded. |
| `services/resource_admin_service.py` | Chapters only on a BOOK (`not_allowed_for_type` otherwise, on create and on edit). `author` and `chapters` are stored only when entered, so an earlier resource keeps its exact shape. |
| M10 admin | "Author (optional)" for every type; a chapter editor (title, optional pages, add, remove) for books; saved values load back; clearing sends `null`. |
| M02 student | A book page shows author and chapters, or "Author not recorded" / "Chapters not recorded"; other types show "By ..." only when recorded. The source page and original links are unchanged (shown only when stored). Book lists show the author. The Books page has a topic filter next to its subject tabs. |
| M11 import | `author` (any resource) and `chapters` (BOOK only) in `resources.json`, checked by the same schema; a BOOK with neither gives a warning. Lectures take neither. See `docs/modules/M11.md`. |

## Checks

| Check | Result |
|-------|--------|
| `tests/test_book_details.py` (23 tests) | pass. Stored with the exact old shape when empty; chapter without pages stores only a title; admin read; student book page and cards; "missing is missing" for an old record; found by subject and by topic; an unpublished book shows nothing; 12 bad values (blank, spaces, too long, number, empty list, bare strings, blank title, unknown chapter field, over 60) give 422 and store nothing; trimming and the limits; edit keeps, changes and clears (null); chapters refused on a note, also by an edit. |
| Import (`tests/test_seed_safety.py`, 15 new tests) | an unfilled book imports unchanged with a warning; filled values are stored and a page-less chapter has none; only the missing detail is named; each bad value names the file and key; chapters on a note are a problem while an author is fine; a lecture refuses an author field; adding details to a draft updates it and to an approved one is a conflict that writes nothing. |
| Existing shape tests | the admin card, admin detail and lecture card exact-shape tests now include `author` (null) and `chapters` ([]). That is the only change to existing expectations. |
| Frontend (`materials.test.tsx` 4 new, `MaterialFormPage.test.tsx` 4 new) | book page with author, chapters, pages shown only when recorded and the source link; the "not recorded" lines; author on another type only when recorded; books list with author and subject/topic filters sending `topic_id`; create with author and chapters, blank rows left out; nothing sent when nothing entered and no chapter editor for a note; pages without a title and a 201-character author refused; edit loads saved values and sends `null` to clear them. |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |
| `uv run pytest -q` on MongoDB 6.0.4 | **1353 passed, 24 skipped** (the optional semantic model group is not installed, as in CI). Before this task: 1315 passed. A first full run found the two exact-shape tests above failing; they were updated and re-run with the rest of the card tests. |
| `npm run lint`, `npx prettier --check .`, `npm test`, `npm run build` | clean; **344 passed** (336 before) |

## Limits

- Not run on MongoDB 8.0 or Windows, and not in a real browser (the screens are covered by Vitest).
- No author search or filter: FR-010 asks for subject, topic, type and year, and the `title` text index is unchanged.
- Chapters belong to the book record as a whole, not to a topic: "relevant chapters" are the ones the author lists.
- `author` is free text typed by an admin and is not checked against the book. Team-written versus official stays on the source (`source_kind`).
- The contracts doc (API-09, API-10, API-26, API-27, API-42, API-54) does not list the new fields yet.
