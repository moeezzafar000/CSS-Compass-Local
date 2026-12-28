# A1.17 evidence: library search inside note text (FR-010)

Branch `feat/M02-search-note-text`, from `feat/M08-retrieval-comparison` (A1.16, PR 60, top of the stack 51 to 60; none merged when
this was built). Requirement: FR-010 (and FT-02). Decision D26. Modules: M02 (search), M11 (indexes, restore).

## The problem

API-09's `q` used a text index on `title` only, so a word that appears only inside a note was never found. MongoDB allows one
text index per collection, on 6.0 and 8.0 alike. Creating a title-and-body index beside the existing `title_text` fails. Checked by
hand on the Mac's MongoDB 6.0.4: `createIndex` returned code 85 IndexOptionsConflict ("An equivalent index already exists with a
different name and options"). A `$text` query with no text index fails with code 27 IndexNotFound ("text index required").

## What changed

- `app/db/indexes.py`: the `resources` text index is now `resources_text_v2` on `title` (weight 10) and `body_markdown` (weight 1),
  English. `indexes.create` drops every other text index on the collection before it builds a text index. It ignores
  IndexNotFound (another process dropped it first) and never touches non-text indexes. `ensure_all` uses it on every start-up
  (API, worker, scripts) and in the restore's index step.
- `app/repositories/resources.py`: the repository safety net uses the same `indexes.create`. With `q`, the order is text score,
  then newest change, then id (`_paging.find_page` takes an optional sort). Without `q` the order is unchanged. A `$text` search
  that finds no text index raises `TextIndexMissingError`.
- `app/services/materials.py`: that error becomes 503 `DEPENDENCY_UNAVAILABLE`, retryable, "Search is being prepared. Try again in
  a moment.", never an empty list.
- Frontend: the search box says "Search titles and note text", and the library page's helper says the search covers the text of
  notes. A failed search already showed an alert with Retry.
- Unchanged: only PUBLISHED resources match (drafts, pending, rejected, withdrawn never do); subject, topic, type and year filters;
  sign-in required; no bodies in the list. No new collection or dependency.

## Checks

- `tests/test_search_note_text.py` (13 tests), all run on MongoDB 6.0.4:
  - a body-only word is found, with stemming;
  - a title match ranks before a newer body match, and without `q` the order is still newest first;
  - drafts, pending, rejected and withdrawn text never match;
  - every filter combines with `q`;
  - paging gives a true total with no item lost or repeated, and no bodies;
  - sign-in is required;
  - a search while the index is missing is a retryable 503, and browsing still works;
  - the old index clashes without the upgrade (code 85);
  - start-up replaces `title_text` with `resources_text_v2` and the data is untouched;
  - a second start-up is a no-op;
  - the repository path upgrades too;
  - a concurrent drop (IndexNotFound) is tolerated, while any other drop failure is raised;
  - other indexes are kept.
- `tests/test_backup_restore.py`: a backup taken with the old `title_text` index restores with `resources_text_v2` and body
  search works (real `mongodump` / `mongorestore`).
- `tests/test_errors.py`: expects the new index name.
- Frontend: `materials.test.tsx` checks the new wording and the 503 alert. `npm run lint`, `npx prettier --check .`,
  `npm test` (345 passed) and `npm run build` are clean.
- Full backend suite on MongoDB 6.0.4 with the `semantic` group installed: 1444 passed, 0 skipped. Ruff check and format clean.

## Not checked

**MongoDB 8.0 was not run.** Only 6.0.4 is installed on this Mac. Downloading another server was not approved, and CI runs 6.0.
Per the MongoDB manual (text index restrictions, all versions through 8.0), a collection holds at most one text index. The
upgrade uses only `listIndexes`, `dropIndex` and `createIndex`, which behave the same on 8.0. Run
`uv run pytest tests/test_search_note_text.py` on a teammate's 8.0 machine to confirm.
