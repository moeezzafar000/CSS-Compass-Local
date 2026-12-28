# A1.22 evidence: marking is no longer held up while search data is built

Branch `fix/M08-index-in-small-batches`, from `develop` at 2fb3753 (PRs 51 to 65 merged). Requirement: NFR-02.
Decision D31. This fixes the first "larger fault" listed in `docs/evidence/A1.21/README.md`.

## The fault

The worker ran one loop: mark attempts, then index any new or changed resources for search. With many resources
waiting (after a seed, an import or a restore), one indexing pass of about 300 resources took 16 s or more,
and attempts submitted during it waited until it ended.

## The fix

- `services/retrieval.sync` takes an optional `budget_seconds`. It stops after the resource that uses up the budget
  and reports what is left in `SyncReport.remaining`. It always indexes at least one resource, so it cannot stall.
- The worker passes `SEARCH_SYNC_BUDGET_SECONDS = 0.5`. When resources are left it goes on in the next cycle, without
  the usual 30 s wait, logging `Search data in progress: N resources indexed so far, M left`. The `Search data: ...`
  line still appears once, with the totals, when everything is indexed.
- `scripts/index_resources.py` (the manual rebuild) has no budget and indexes everything at once, as before.
- Cost: the first full indexing of many resources takes longer, because marking cycles and the 2 s poll sit between
  the batches. Search finds a new note later, not wrongly: until it is indexed it is simply not found yet.

## Measurement

Same tool and data as A1.21, with a new `--during-indexing` option: the 50 MCQ submissions (30 MCQs each, 10 clients)
start as soon as the worker has loaded its models, while it is still indexing 311 resources (827 chunks).

Command, in `backend/`:
`MONGODB_URI=mongodb://localhost:27017/css_compass_a21_scratch uv run --group semantic python -m scripts.nfr_checks.run --during-indexing --out <new folder>`

Measured on 27 Dec 2026 on the A1.21 machine (Apple M1, 8 GB, macOS 26.6.2, MongoDB 6.0.4, everything on one
laptop), synthetic data only; the scratch database was dropped after each run. Seconds, nearest-rank percentiles.

| Run | Indexing during the whole MCQ run | Submit to COMPLETED result p50 | p90 | p95 | max | Queue wait p95 | Search data done, s after the MCQ run began | Load average at start |
|---|---|---|---|---|---|---|---|---|
| Before (develop 2fb3753) | No: it ended during the run | 1.367 | 15.009 | **15.062** | 15.106 | 14.960 | 24.3 | 2.58 2.56 2.64 |
| After (this branch) | Yes | 1.988 | 2.027 | **2.190** | 2.242 | 2.131 | 73.4 | 2.25 2.44 2.60 |

Target: p95 ≤ 3 s. Both runs: 50 attempts COMPLETED, 1,500 items MARKED. Full output: `before-results.json` and
`after-results.json` (this folder), including the worker's search log lines (29 progress lines, then
`Search data: 311 resources indexed (827 chunks), 0 stale chunks removed`).

The before run's 15 s is worse than the 8.9 s seen in A1.21 run 3 because here the submissions began earlier in the
indexing pass. The after p50 (1.99 s) is higher than the A1.21 run 4 p50 with no indexing (1.52 s): each cycle now
spends up to 0.5 s indexing before its 2 s sleep, so a cycle is about 2.5 s long.

## Not measured

MongoDB 8.0, Windows, a separate server, more than 10 clients, real content. One run each, not repeated.
