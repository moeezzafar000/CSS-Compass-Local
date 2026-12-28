# M08 refusal limit evidence (D42)

Plan and result: `docs/experiments/M08-refusal-limit.md`.

- `build_queries.py`: every query and label, **written by an AI (Claude) on 28 Dec 2026**, not reviewed by a person. Builds the two files below.
- `tuning_queries.csv` (86, DEV) and `heldout_queries.csv` (82, TEST, SHA-256 `add6df39...26d74`, locked in commit 0f2a048 (16fbd7b after the rebase onto PR 75) before tuning).
- `tuning_summary.csv`, `tuning_manifest.json`: `python -m scripts.m08_compare.run --data-kind ai-written` at commit 0f2a048 (same files as 16fbd7b), real `all-MiniLM-L6-v2`, MongoDB 6.0.4.
- `heldout_summary.csv`, `heldout_detail.csv`, `heldout_manifest.json`: `python -m scripts.m08_compare.heldout --candidate 0.45`, run once. IDs and numbers only.

The 51 notes are the two approved demo batches (not in Git); the combined file's SHA-256 is in the plan.
