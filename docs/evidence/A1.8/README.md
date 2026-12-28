# A1.8 evidence: import safety

Branch `fix/M11-import-safety`, from `develop` at `0c4ea49` (A1.7 merged as #50).
Requirements: FR-060, FR-063, FR-071, BR-01 (FR-053 and BR-02 untouched). Decision D17. Module notes: `docs/modules/M11.md`.
All data is synthetic (the placeholder fixtures, copied and broken on purpose inside the tests). Nothing real or drafted
was imported, `--reset` was never run, and `css_compass` was not touched: every database used was a throwaway one
(`css_compass_a18_demo` for the command-line runs, `css_compass_a18_test` for pytest), now dropped.

## Audited defects (DATA_REQUIREMENTS.md sections 9 and 10, rechecked on `0c4ea49`)

1. A repeated key overwrote the first record without a word (58 questions read, 57 stored).
2. No dry run.
3. No checks for `source_kind`, topic and subject match, YouTube links, `past_paper`, or files with a byte-order mark.
4. `--reset` dropped any database.
5. Everything was published at once, with a reviewer named who had reviewed nothing; re-running overwrote edits made in the app.

## What changed

1. All file checks run before the first write and are reported together (`seed_build.py`, `seed_checks.py`): repeated keys
   (also across files, and in other case), repeated JSON fields, unknown fields, topics of another subject, source rows
   (kind, permission basis, date, url, columns), the admin form's own resource rules (so a lecture must be a YouTube link
   in real content), official-paper sources, a question's rubric subject and type, past-paper year and number, mixed content
   sets, BOM files.
2. `--dry-run` builds the same plan as the real run and prints the same table; it writes nothing, not even indexes.
3. Imported content is DRAFT with no reviewer, approver or publication date; sources carry no reviewer. `--publish` works
   only for the placeholder set (decision D17, SRS 3.4).
4. A stored record that is approved, rejected, withdrawn or edited and differs from the file is a conflict: the run stops
   before writing and lists it. Untouched drafts are updated, identical records are left alone, accounts are never touched.
   A database that already holds the other content set is refused. Same files again: zero writes, same ids.
5. A failing write is undone (the collections are restored from what the run recorded). A crash of the whole process cannot be.
6. `--reset` needs a database name ending in `_demo` or `_test`, `--confirm-reset NAME`, and no non-`@example.test` account.
   Files are checked before anything is dropped.

## Checks

- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- `uv run pytest -q` on MongoDB 6.0.4: **1173 passed, 23 skipped** (MiniLM tests, model not installed). Not run on MongoDB 8.0
  (not installed on this Mac); the code uses only collection-level `bulk_write`, `find`, `count_documents` and `$ne`/`$nin`.
- New: `tests/test_seed_safety.py`, 47 tests. Highlights: the audit's repeated key is named; a dry run changes nothing and
  its table equals the real run's, on an empty and on a filled database; the placeholder files import twice with identical
  documents; an approved question survives a changed file and the run writes nothing at all (not the other 29 drafts either);
  reset is refused without the confirmation, on `css_compass_live`, and with a real account present; an injected failure in
  the middle of a write leaves the database byte-for-byte as before; real content cannot be published.
- Existing `tests/test_seed.py` and `tests/test_attempts_seed.py` now ask for `publish=True` (the demo needs published data).
- Command-line run on `css_compass_a18_demo`: dry run, first import (draft), repeat (all unchanged), `--publish` (drafts
  promoted), repeat (all unchanged); a copy with one question repeated stops with
  `questions_mcq.json MCQ-01: repeats the question key 'MCQ-01' (listed twice in this file)`.

## Limits

- The draft data packs brought from ChatGPT were not opened or imported; the checks are tested on the placeholder
  fixtures only. A real file may reveal a rule that is too strict or too loose.
- Items 2 to 4 of section 10 (book author and chapters, MCQ explanation, tag-only past papers, rubric links by key) are not
  done. Rubric concept `resource_ids` are still raw database ids and are not checked.
- There is no bulk approve screen: a large draft import has to be submitted and approved item by item.
- The undo covers failed writes, not a killed process. Run the same import again to finish after a crash.
- No browser run was done for this task (the change has no screen).
