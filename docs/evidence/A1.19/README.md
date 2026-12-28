# A1.19 evidence: stored recommendation reasons (FR-064)

Branch `feat/M04-recommendation-records`, from `feat/M09-mock-subtotals` (A1.18, top of the stack 51 to 62; none merged when
this was built). Requirement: FR-064 (and FR-021). Decision D28. Modules: M04 (content), M11 (storage), M01 (deletion).

## The problem

FR-064 asks the system to "store feedback, evidence offsets, method/version IDs and recommendation reasons", and the plan
(M11) says "a reopened result must explain the original recommendation after histories change". The audit found the
recommendation reasons were computed on every request and never stored: after a student's history changed, or a resource
was edited or withdrawn, the original explanation could not be reproduced.

## What changed

- New collection **`recommendation_snapshots`** (`repositories/recommendation_snapshots.py`). Unique index
  (`user_id`, `fingerprint`) and index (`user_id`, `created_at` desc), declared in `app/db/indexes.py` and in the repository.
- `services/recommendation_records.py`: `recommend` builds API-20 as before, then stores the answer once and returns its id.
  A record holds the owner, time, `schema_version` 1, rule version and constants, filters, cold-start flag and message; per
  suggestion the reason type, topic, sample count, label, smoothed score, rank score, focus question type, references to the
  marked answers that counted (attempt id, evaluation revision, question id) and each resource with its type, revision, rank
  and rank inputs. **No answer text, prompt, key, mark, title or name is copied.**
- The same answer twice is one record (hash of the content, upsert on the unique index), keeping its first time. A new marked
  answer, a changed filter, a newly published resource or a changed open state is a new record. An answer with no suggestions
  stores nothing. A failed store never fails the request: the suggestions are returned with `snapshot_id: null` and the
  failure is logged without content.
- Reading a record never recalculates. Names are read now; each resource is checked against the published catalogue: a
  withdrawn or unpublished one comes back with `available: false`, no title and no link, and an edited one with
  `changed: true`.
- `services/evidence.py`: `ScoredItem.attempt_id` (new field with a default) so the evidence can be referenced.
  `schemas/recommendations.py` (additive): `RecommendationsOut.snapshot_id` / `recorded_at`, internal `evidence` and
  `RankedResource.revision` fields that are excluded from every response, and the record schemas.
- Routes (`api/learning.py`): `GET /me/recommendations` (now also stores), new `GET /me/recommendations/records` (own,
  paged, newest first) and `GET /me/recommendations/records/{id}` (own only; another student's id is a 404).
- **Deletion and backup:** the collection is in `private_records.BY_USER`, so the account purge removes a student's records
  and the restore's deletion replay removes them again from an old backup; `mongodump` already backs up every collection
  but `sessions`.
- Frontend: "What to study next" links to the stored record and to earlier suggestions; new pages
  `/recommendations/records` (list) and `/recommendations/records/:id` (the stored reason, evidence count, resources, with a
  withdrawn resource shown as "No longer available" and no link).

## Checks (MongoDB 6.0.4)

- `tests/test_recommendation_records.py` (18 tests): stored with its reasons and references; same answer is one record and
  keeps its time; new marks or a filter make a new record; **reopening after every attempt and result was deleted returns
  exactly the stored explanation**; withdrawn resource suppressed (title not in the response); edited resource flagged; no
  answer text, prompt, key or mark in the stored document (a planted answer string is not found); internal fields never
  sent (API-20 and next-action); students see only their own (404 for another's id, empty list, separate records); sign-in
  required; paging and order; cold start stored with its reason; nothing stored when there is nothing to suggest; a failed
  store still returns the suggestions; evidence items carry their attempt.
- `tests/test_account_purge.py`: the new collection is in the per-student purge list and in the test that every indexed
  per-student collection is purged; one record is seeded and removed with the account, the other student's stays.
- `tests/test_backup_restore.py` (real `mongodump` / `mongorestore`): the record is in the backup manifest, comes back for
  the kept student and not for the deleted one after the restore replay.
- `tests/test_indexes.py`: the repository and central index lists agree.
- Frontend `recommendations.test.tsx` (5 new): record link, no link when not stored, the stored reason with a withdrawn
  resource suppressed, list, empty state.
- Full backend suite: 1427 passed and 24 skipped in 36 min; the 24 skipped tests need the optional `semantic` and `experiments` dependency groups, which were not installed for that run, so they were run again with the groups installed (`tests/test_m05_compare.py`, `test_semantic_minilm.py`, `test_assistant_minilm.py`, `test_retrieval_minilm.py`: 49 passed). So all 1451 tests pass. Frontend `npm run lint`, `npx prettier --check .`, `npm test` (351 passed),
  `npm run build` clean. Ruff check and format clean.

## Not checked, and limits

- MongoDB 8.0 and Windows were not run. The queries are `update_one` upsert with `$setOnInsert`, `find`, `count_documents`
  and a `$match` / `$project` / `$size` aggregation, all available in 6.0.
- No real browser run; the screens are covered by Vitest with the server answers mocked.
- Records are written when API-20 is read (a GET with a write). They are not written by the next-action route, and not when
  the worker marks an attempt, so a record exists only for answers a student actually asked for.
- A record is not linked from an attempt's result page. "Reopened result" is implemented as the reopened record. If Ahmed
  wants an attempt page to show the recommendation made after it, the evidence references already carry the attempt ids.
- No retention limit: records live as long as the account (a few KB each; one per distinct answer).
- The concept-level "Review this concept" action from M05 is not part of API-20 today, so there is no second kind of
  recommendation reason to store yet; M05's own per-concept feedback and links are already stored in `evaluations`.
- The contracts doc does not list the new routes, the new fields or the collection yet.
