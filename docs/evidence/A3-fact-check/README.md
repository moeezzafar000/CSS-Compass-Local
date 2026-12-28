# Fact checker for written answers: quick test

27 Dec 2026, branch `feat/M05-fact-check`, on top of PR 69. Requirement FR-026; NFR-12 stays **Blocked**. Decision D36.
Plan and pass rule, committed before any score: `docs/experiments/M05-fact-check.md`. All numbers: `quick.json`.

**The ready-made model did not pass, so it was not added to the app.** It does notice wrong facts, but it also
flags too many correct answers.

These are school science answers (SciEntsBank, development part: 4,969 answers, 135 questions). **This is not CSS accuracy.**

Today the app shows 137 contradictory answers and 865 correct answers as "detected". Of those, the checker flags:

| Limit | Wrong facts caught (of 137) | Correct answers flagged by mistake (of 865) |
|---:|---:|---:|
| 0.50 | 66 (48%) | 114 (13.2%) |
| 0.70 | 61 (45%) | 98 (11.3%) |
| 0.90 | 47 (34%) | 80 (9.2%) |
| 0.95 | 45 (33%) | 69 (8.0%) |
| 0.99 | 31 (23%) | 39 (4.5%) |
| **Needed** | **at least 33%** | **at most 5%** |

- At 0.90 it would flag more correct answers (80) than wrong ones (47).
- At 0.99, the only limit with few enough false alarms, it caught 23% (95% interval 12% to 35%). The precision of
  "detected" went from 0.562 to 0.570, and the interval of that gain includes zero (-0.005 to 0.021).
- The signal is real: a contradictory answer gets a higher contradiction score than a correct one 82 times in 100 (AUC
  0.82). The model's "agrees" score was worse than MiniLM similarity at finding correct answers (0.61 against 0.68).
- The 80 mistakes at 0.90 come from 28 questions, 20 of them from a single one. In the one answer read per question, most
  are correct answers in different words, such as "easier to lift" for "less effort".

## Not done
- The final test on Beetle (electronics) was not run, as the plan says. Its two test files were downloaded and their
  hashes recorded, but no answer or label was read or scored, so they are still free for one future test.
- No training. Training on marked answers might reduce the false alarms; that is untested.

## Checks
- The counts in the table were recomputed from the per-answer scores with separate code and match.
- `cd backend && uv run pytest tests/test_m05_factcheck.py` (6 tests, no model needed).

Run again: `uv sync --group semantic --group experiments`, then `uv run --with pyarrow python -m
scripts.m05_factcheck.run quick --scientsbank train.parquet --out DIR`. The model is
`cross-encoder/nli-deberta-v3-small` (Apache-2.0), revision `fa280487`, about 580 MB. Data and model are not in Git.
