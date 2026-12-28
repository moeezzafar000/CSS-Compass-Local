# A1.7 evidence: PDF limit and reversible withdrawal

Branch `fix/M02-upload-limit-and-withdraw-restore`, from `develop` at `ee85c47` (A1.6 merged as #49).
Requirements: FR-054 (primary), FR-053 and BR-02 (withdrawal). Decision D16.
All data is synthetic (tiny made-up PDFs inside the tests). Nothing real was imported.

## Audited defects

1. FR-054: an 11 MiB PDF was accepted because the limit was 20 MB, and a file named `.exe` with a PDF signature was accepted.
2. BR-02 and FR-053: a withdrawn item could not be edited or published again (409), although the SRS says unpublish is reversible.

## What changed

1. The upload limit is 10 MiB (`MAX_FILE_BYTES`), on the server and in the admin form. The file name must end in `.pdf`
   (case-insensitive) as well as start with the PDF signature. The name is only checked: the stored path is a generated key.
2. New review decision `RESTORE`: WITHDRAWN to DRAFT, with a required reason, for resources, questions, rubrics and articles.
   A restored item is a draft: students cannot see it, and it must be submitted and approved again with every normal approval
   check. Restored resources have `published_at` and `reviewer_id` cleared until re-approved. The audit trail gets a
   `RESTORE` line; version history and old attempt snapshots are not touched.
3. Admin screens show "Restore as draft" on withdrawn items.

## Checks

- `uv run pytest` on MongoDB 6.0.4: 1126 passed, 23 skipped (MiniLM tests, model not installed). Not run on MongoDB 8.0.
- New tests: 10 MiB limit and exactly-10-MiB accepted, `.exe`, `notes`, empty and traversal names rejected, `.PDF` accepted,
  restore for a resource and a question (reason required, hidden until re-approved, full audit trail), transition table.
- Frontend: lint, Vitest admin tests (51) pass, new test for the restore button.

## Limits

No screen or API creates subjects, topics or sources (FR-053 stays Partial). No browser run was done for this task.
