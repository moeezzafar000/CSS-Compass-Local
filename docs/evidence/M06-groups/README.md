# M06 question grouping evidence (D43)

Plan and result: `docs/experiments/M06-question-groups.md`.

- `labels_source.py`, `topic_labels.csv`, `groups.csv`: labels **written by an AI (Claude) on 28 Dec 2026** for the 131 question summaries of the 19 approved past papers, locked in commit e96f4ee (184a74a after the rebase) before any method was written. No person reviewed them.
- `run_manifest.json`: choices on CA, scores on PA, the rule and its verdict (neither feature enters the app).
- `run_topic_detail.csv`, `run_group_detail.csv`: PA suggestions and groups for both methods. IDs and numbers only.

The papers file (not in Git) has SHA-256 `e4aab532...da14`; the notes file is the one in `docs/evidence/M08-refusal/README.md`.
