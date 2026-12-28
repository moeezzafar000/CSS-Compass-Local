# A1.11 evidence: M05 comparison and scoring tools

Branch `feat/M05-comparison-tools`, from `fix/M05-model-failure-keeps-marks` (A1.10, PR 53, stacked on PR 52 and PR 51; none
merged when this was built). Requirements: NFR-12 (harness only), SRS 6.8 Table 132 E1 to E3, plan section 5, protocol D24.1.
Decision D20. How to use the tools: `docs/experiments/M05-comparison.md`.

**There are no real answers and no human labels.** Everything below is synthetic development output: answers and labels I wrote
to exercise the tools. It is not accuracy evidence and must not be reported as a result. The application is unchanged: thresholds
`m05-provisional-2026-12-06` (0.35 / 0.60), numeric index off. No held-out TEST material or private archive was opened.

## D21 kit

Unpacked outside the repository (scratch folder) and read: `score.py`, `agreement.py`, `diagnostics.py`, `selftest.py`,
`export_template.csv`. None of its scripts was run. Its scoring logic was ported to `backend/scripts/m05_compare/metrics.py`
with three changes (decision D20): the negation guard applies only at score >= low, as in the app; an input note makes an
answer ineligible; any number of concepts, weights normalised. The export keeps the kit's 14 template columns first and in order.

## What was added

- `scripts/m05_compare/tfidf.py`: E1 as a `SentenceEncoder` (scikit-learn `TfidfVectorizer`, lowercase, `n't` -> `not`, word 1-2
  grams, no stopwords or lemmas, L2 norm), fitted on rubric targets and DEV answers only; vocabulary hash and out-of-vocabulary count.
- `scripts/m05_compare/export.py`: runs both methods through the app's `evaluate_answer` on every answer; one row per answer and
  concept; no answer text; manifest with commit, evaluator settings, MiniLM revision and file hashes, TF-IDF vocabulary hash, input
  file hashes. A TEST export must reproduce the DEV vocabulary hash. Nothing is overwritten.
- `scripts/m05_compare/labels.py`: label join (every decision labelled, no extras) and two-marker agreement (exact agreement,
  quadratic weighted kappa, 3 x 3 table).
- `scripts/m05_compare/score.py` and `metrics.py`: DEV tuning on the SRS grids (171 TF-IDF pairs, 9 MiniLM pairs) with the
  precision >= 0.80 rule and predeclared ties; lock file; frozen one-time TEST run (script hash, data kind, no shared response,
  author, prompt or family); P, R, F1, TP/FP/FN/TN, eligibility, eligible precision, coverage MAE, kappa, 3 x 3 table, per
  subject; E3 without the uncertainty abstention; family bootstrap (seed 2027, 1,000 draws); NFR-12 conditions, which synthetic
  data can never meet.
- `data/fixtures/m05_comparison_synthetic.json`: 12 synthetic answers on 4 placeholder rubrics (2 PA, 2 CA), with synthetic labels.
- `pyproject.toml`: new `experiments` group, `scikit-learn==1.9.1` (already in the lock through sentence-transformers). CI installs it.

## Synthetic end-to-end run (real MiniLM, synthetic data)

`export` -> `labels join` -> `score dev --data-kind synthetic` on the synthetic fixture, with the real model:
`sentence-transformers/all-MiniLM-L6-v2` revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (model.safetensors sha256
`53aa5117...28d9db`), sentence-transformers 6.3.0, torch 2.15.0, scikit-learn 1.9.1. TF-IDF vocabulary 1,144 terms from 85
texts, 0 of 95 encoded inputs out of vocabulary. 48 concept decisions, 1 of 12 answers unsupported (a keyword list).

The run completed and every number was computed. The numbers themselves mean nothing: I wrote both the answers and the labels,
and the answers reuse the rubric aliases, which favours word overlap. They are not recorded here as results. The D24.1 design
checks were reported as not met (4 prompts instead of 18, no six authors per prompt), as expected.

## Checks

- `tests/test_m05_compare.py`: 26 tests (status boundaries against the app's rule on every grid pair, eligibility and E3, weights,
  undefined metrics, kappa against scikit-learn, tuning and its ties, unqualified grids, seeded bootstrap, TF-IDF negation and
  hashing, no TEST answers in the fit corpus, same inputs to both vectorisers, no answer text in the export, unsupported input,
  label join completeness, DEV run and no overwrite, invalid rows, frozen TEST run with leak and script-change refusals, agreement).
- Full backend suite on MongoDB 6.0.4 with the `experiments` and `semantic` groups installed: 1256 passed, 0 skipped (the 23 MiniLM
  tests ran too). This run includes A1.10. Ruff check and format clean. MongoDB 8.0 not run. Frontend unchanged.
