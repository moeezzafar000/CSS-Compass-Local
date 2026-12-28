# A1.16 evidence: M08 retrieval comparison, MiniLM against BM25 (E5, DEV only)

Branch `feat/M08-retrieval-comparison`, from `feat/M02-book-details` (A1.15, PR 59, top of the stack 51 to 59; none merged when
this was built). Requirements: FR-045 (threshold calibration), SRS 6.8 Table 131 and Table 132 E5, plan section 5. Decision D25.
How to use the tool: `docs/experiments/M08-retrieval-comparison.md`.

**The data is draft.** The D21 kit's 24 notes and 20 DEV questions with their relevance labels were written with AI help and no
person has reviewed them. The numbers below are development output on that draft data. They are not evidence of retrieval
quality, and the application's threshold was not changed on them: it stays 0.45. The drafts are not in Git. No held-out TEST
material or private archive was opened (the kit holds no TEST folder; the tool refuses TEST rows and paths).

## D21 kit

Unpacked outside the repository (scratch folder), archive sha256 `653d339f...26303b1fa`, same files as the copy unpacked for A1.11.
Read `retrieval.py` (the D11 BM25 helper), `README.md` and `Research-plan.md`. No kit script was run. As shipped, `retrieval.py`
looks for `DEV/retrieval_queries.csv` and a top-level `resources.json`, but the kit has `dev/` with both files inside, so it would
not run as packed. Its BM25 formula was ported to `backend/scripts/m08_compare/bm25.py`, and the port reproduces all 200 rows of
the kit's stored `results/bm25_detail.csv` (10 cut-offs x 20 queries) exactly.

## What was added

- `scripts/m08_compare/run.py`: publishes the notes into a new `_scratch` database, indexes them with `retrieval.sync()`, runs
  `retrieval.search()` at every MiniLM threshold and BM25 on whole notes and on the app's chunks, for three scopes (topic,
  subject, all); writes `summary.csv`, `detail.csv` and `manifest.json` into a new folder; drops the scratch database.
- `scripts/m08_compare/metrics.py`: Recall@5, MRR@5, rejection, false refusal, denominators, source-validity checks, the
  predeclared suggestion rule.
- `scripts/m08_compare/data.py`: input checks (DEV only, no TEST or private folders, labels inside the query's topic, answerable
  flag, 1,000 characters, unique IDs, no VIDEO).
- `data/fixtures/m08_retrieval_synthetic_notes.json` and `..._queries.csv`: 8 invented notes, 8 answerable and 3 unsupported
  synthetic queries, for the tests.
- No new dependency (BM25 is plain Python), no new collection in the application, no change to the app's code or settings.

## Development run on the draft kit data (real MiniLM)

`sentence-transformers/all-MiniLM-L6-v2` revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, sentence-transformers 6.3.0, torch
2.15.0, MongoDB 6.0.4, commit `2a7fada` plus this branch's uncommitted tool. Inputs: `dev/resources.json` sha256 `cdfbecdf...0aa34`,
`dev/retrieval_queries.csv` sha256 `436af873...e2577`. 24 notes, 54 chunks, 20 queries: 15 answerable, 5 unsupported, 11
families. Largest pool: 4 notes by topic, 12 by subject, 24 for all. The output folder stays outside the repository.

MiniLM, topic scope (the assistant's filter). Denominators: 15 answerable, 5 unsupported.

| Threshold | Recall@5 | MRR@5 | Rejection | False refusal |
|---|---|---|---|---|
| 0.00 to 0.25 | 1.0000 | 0.9667 | 0.0 (0 of 5) | 0.0 |
| 0.30 | 1.0000 | 0.9667 | 0.2 (1 of 5) | 0.0 |
| 0.35, 0.40 | 0.9667 | 0.9667 | 0.4 (2 of 5) | 0.0 |
| **0.45 (in use)** | **0.9333** | **0.9667** | **0.4 (2 of 5)** | **0.0** |
| 0.50 | 0.7667 | 0.7667 | 0.6 (3 of 5) | 0.2 (3 of 15) |
| 0.55 | 0.5333 | 0.6000 | 1.0 (5 of 5) | 0.4 (6 of 15) |
| 0.60 | 0.3667 | 0.4000 | 1.0 | 0.6 |
| 0.75 and above | 0.0 | 0.0 | 1.0 | 1.0 |

BM25 on whole notes, topic scope (the kit's original): cut-off 0 and 1 Recall@5 1.0, MRR@5 0.9222, rejection 0.0; cut-off 2 the
same with rejection 0.2; cut-off 3 Recall@5 0.80, rejection 0.4; cut-off 4 Recall@5 0.60, rejection 0.8, false refusal 0.33. This
matches the kit's own stored sweep. BM25 on the app's chunks, topic scope: MRR@5 0.8444 at cut-offs 0 to 2; cut-off 3 Recall@5
0.9333, rejection 0.4.

Wider scopes: MiniLM's Recall@5 and MRR@5 were the same in all three scopes at every threshold (no note from another topic or
subject outranked a relevant one); at 0.30 to 0.40 the widest scope rejected one unsupported query fewer. BM25 on whole notes
over all 24 notes had MRR@5 0.90 at cut-offs 0 to 3.

What this draft data suggests, for Ahmed to decide:
- At 0.45 MiniLM returns every relevant note for 13 of the 15 answerable queries and one of two for the other two (Recall@5
  0.93), puts a relevant note first almost always (MRR@5 0.97) and refuses no answerable query, but it refuses only 2 of the 5
  unsupported ones.
- The three unsupported queries that get through at 0.45 ask for a specific figure (a yield, a city's rate, a count of teachers)
  on a topic the notes do cover; their best chunks score 0.47 to 0.52. A similarity threshold cannot tell that the figure itself
  is missing, so a threshold change alone will not fix this.
- No threshold refuses all unsupported queries without also refusing many answerable ones: 0.55 refuses all 5 but also 6 of 15.
- The predeclared suggestion rule picks 0.55 for MiniLM, because it weighs the 5 unsupported queries as much as the 15
  answerable ones. On this data that trade looks poor; 0.45 or 0.50 are the more plausible choices. Five unsupported queries are
  too few to choose on, and the labels are unreviewed.
- At the topic scope MiniLM ranked a little better than BM25 (MRR@5 0.97 against 0.92 on whole notes). With at most four notes per
  topic, this says little.

## Checks

- `tests/test_m08_compare.py`: 28 tests (BM25 by hand, ties and zero scores, best chunk; DEV-only rows, TEST and private folders,
  bad labels, over-long query, duplicates, VIDEO; Recall@5, MRR@5, rejection, false refusal, denominators; invalid results stop
  the run; suggestion rule and ties; `minilm` rows equal a direct `retrieval.search`; a note without chunks stops the run; the
  command writes a labelled report, drops the scratch database, refuses a non-scratch or non-empty database and never overwrites).
- Synthetic run with the real model: completed, scratch database dropped (no `_scratch` database left afterwards).
- Full backend suite on MongoDB 6.0.4 with the `semantic` group installed: 1430 passed, 0 skipped (about 20 min). Ruff check and
  format clean. Frontend unchanged. MongoDB 8.0 and Windows not run.
