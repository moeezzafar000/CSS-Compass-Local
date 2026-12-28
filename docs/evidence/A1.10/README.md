# A1.10 evidence: a failing feedback model keeps the MCQ marks

Branch `fix/M05-model-failure-keeps-marks`, from `feat/M04-learning-flow` at `e806221` (A1.9, PR 52, stacked on PR 51; neither
merged when this was built). Requirements: FR-016, FR-024 and IT-04 in part (plan M05: "Distinguish ... unavailable model ...
Missing rubric or failed model must never produce invented evidence"). Decision D19. Module note: `docs/modules/M09.md`.
All data is synthetic (test factories). Every database used was a throwaway one (`css_compass_m05f_test`).

## Audited defect, reproduced before the fix

With `SEMANTIC_MODEL_ENABLED=true` and a model that fails to load, an attempt with one correct MCQ and one written answer went
through the three retries and then became `EVALUATION_FAILED` with **no result stored**: the MCQ mark was lost. A scratch test
on the branch base printed:

```
STATUS EVALUATION_FAILED overall None evals 0
```

The same happened for any error raised while the model runs (for example a `RuntimeError` inside `encode`).

## What changed

- `services/assessment_engine.py`: the run with `retry_count` 3 (the last allowed try) is marked `final_try`.
- `services/assessment_semantic.py`: a model failure (cannot load, or any error while running other than `KeyError`, `TypeError`,
  `ValueError`) still raises `TransientEvaluationError` before the last try, so the worker retries and a passing glitch heals. On
  the last try it returns `FEEDBACK_UNAVAILABLE` with reason `model_failed`: mark null, no concepts, no coverage index, writing check
  kept, and a plain message ("Your answer is saved. It has not been marked and is not counted as zero.").
- `services/assessment_rules.py`: passes `final_try` through; engine version `m09-2026-12-27`.
- Results page: a written answer whose feedback is unavailable now shows a "Written feedback unavailable" notice above its tabs;
  the reason line comes from the server.
- A failure that is not the model's (the database, a crash) still ends in `EVALUATION_FAILED`.
- Not built: re-running the written part later when the model is back (a second evaluation revision). Follow-up.

## Checks

- New `backend/tests/test_semantic_model_failure.py` (6 tests). With the service changes removed, 4 of them fail (the 2 that pass
  on the base check the unchanged paths: a model that recovers on a retry, and a database failure). With the fix: 6 passed.
- Backend on MongoDB 6.0.4: `uv run ruff check .`, `uv run ruff format --check .`, full `uv run pytest`: 1204 passed, 23 skipped
  (MiniLM tests), 3 failed. The 3 were `tests/unit/test_assessment_rules.py` stubs of the hook without the new `final_try`
  keyword; the stub was updated and that file plus the new file then gave 58 passed. The full suite was run again on the A1.11
  branch, which contains this change (see `docs/evidence/A1.11/README.md`). MongoDB 8.0 not run (not installed on this Mac).
- Frontend: `npm run lint`, `npx prettier --check src`, `npm run build`, `npx vitest run` (324 passed, 1 new).
