# SP-01 (proposal, not implemented): tag-only past-paper records and a paper inventory

Status: **proposed, needs Ahmed's approval.** Written during A1.5 (26 Dec 2026). No code, schema or SRS text was
changed for it. FR-031 asks for "manually transcribed and reviewed past-paper question records"; this proposal is
about what a record may contain and how completeness is recorded.

## Problem

1. **No tag-only record.** The planned dataset has about 140 written questions (20 papers, Pakistan Affairs and
   Current Affairs, 2016 to 2025). For topic history only the year, question number, topic tags, source and a short
   own-words summary are needed. Today every written question needs a rubric version, so 140 rubrics would have to
   exist first (the audit's DATA_REQUIREMENTS section 5.10 says the same and recommends allowing tag-only records).
2. **No inventory record.** The SRS asks to "record every missing paper and official source/file hash" and, in FR-031,
   to show "inventory completeness". The system can show gaps between years (done in A1.5) but cannot say that a year
   is unavailable on purpose, why, or how many questions the real paper had.

## Hazard that shapes the design

Published questions of a subject feed student practice and the mock-paper builder
(`question_versions.find_published_ids`, `find_published_outline`). A past-paper record with no key and no rubric
must never reach those pools.

## Option A: a flag on `question_versions` (recommended)

- New optional field `analysis_only: bool` (default absent = false). Allowed only together with `past_paper`.
- When true: `rubric_version_id`, `key` and `options` are not required; `max_mark` stays (the paper's own mark).
  `require_complete` skips the rubric rule for it; everything else (versions, review, approval, withdrawal) is as now.
- **Guard (must ship in the same change):** the three student pool queries and `find_published_by_question_ids` add
  `analysis_only: {"$ne": true}`; `attempt_snapshots` refuses such an id (422 `question_unavailable`). A test must
  prove that no student route can return one.
- Files touched: `schemas/questions.py`, `services/question_admin_service.py`, `repositories/question_versions.py`,
  `scripts/seed_build.py`, `features/admin/QuestionForm.tsx`, docs. One partial index is not needed.
- Pros: one workflow, one admin screen, versions and history for free. Cons: one forgotten filter in a future query
  would leak a record, so the guard needs a single repository entry point.

## Option B: a separate collection `past_paper_records`

- A new collection and its own content type in `content_workflow`. Nothing can leak into practice because the
  collections are separate.
- Pros: strongest separation. Cons: a new collection and indexes, a second admin screen and a second review path, and
  the trends read moves to it (existing past-paper questions would need a migration or a second source).

## Paper inventory (both options)

A small `paper_inventory` collection: `{subject_id, year, status: RECORDED | UNAVAILABLE, reason, source_id,
file_hash, expected_questions?}` with an admin form. The trends read then reports "unavailable" years by name and can
compare recorded questions with `expected_questions`. Without it, completeness stays "gaps between recorded years".

## Not part of this proposal

The ranking formula (FR-033), the below-five-papers warning and import safety (duplicate keys, dry run, reset guard)
are separate planned tasks.

## Decision needed

1. Allow tag-only records? Option A (recommended) or B.
2. Add the inventory collection now or after the dataset exists?
3. Is a record with an own-words summary as `prompt` acceptable under the SRS wording "manually transcribed" (the
   audit's data rules say not to paste official paper text without permission)?
