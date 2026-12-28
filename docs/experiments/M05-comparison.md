# M05 comparison tools: TF-IDF baseline against MiniLM (A1.11)

SRS section 6.8 (Table 132, E1 to E3), NFR-12, plan section 5, protocol D24.1. These tools
measure; they never change the application. The numeric coverage index stays off, the
application's thresholds stay `m05-provisional-2026-12-06` (0.35 / 0.60), and nothing here
runs inside the API or the worker.

**No real data exists yet.** There are no consented student answers and no human labels. Every
result produced so far comes from the synthetic fixture and is labelled *synthetic development
output*. It is not accuracy evidence and must not be reported as a result.

## What is compared, and why it is fair

`scripts/m05_compare/export.py` runs the application's own evaluator
(`semantic_evaluation.evaluate_answer`) twice on every answer:

| | E1 TF-IDF | E2 MiniLM |
|---|---|---|
| Sentences, windows, single-sentence units | the application's (spaCy, 180 tokens, one-sentence overlap, 30-token overlap for long sentences) | same |
| Token counter for the window limit | MiniLM's tokenizer | MiniLM's tokenizer |
| Targets | each concept's description and aliases | same |
| Input checks (keyword list, repetition, stuffing, short answer) | the application's | same |
| Caution rules and negation guard | the application's, on its own best passage | same |
| Vectors | word 1-2 gram TF-IDF, lowercase, `n't` -> `not`, no stopword removal, no lemmas, L2 norm | frozen `all-MiniLM-L6-v2`, normalised |
| Score per concept | best cosine over targets and units | same |

The TF-IDF baseline is given the encoder interface (`scripts/m05_compare/tfidf.py`), so it
cannot drift from the application's pipeline. A test records every text sent to each
vectoriser and checks the two lists are identical. TF-IDF is fitted on the rubric targets
(known inputs for both splits) and the development answers only; a held-out answer in the fit
corpus is refused. A TEST export must reproduce the development vocabulary hash.

## The export file

One row per answer and concept. The first 14 columns are the D21 kit's
`export_template.csv`, in its order. Seven more columns let the scorer reproduce the
application exactly:

- `tfidf_negation`, `minilm_negation`: the evidence sentence has a negation. Like the
  application, the scorer applies this only when the score reaches the low threshold.
  (`*_caution` is a rubric caution rule, which forces "uncertain" at any score.)
- `input_note`: an input note such as `short_answer` (under 25 words). Such an answer gets
  feedback but never an index, so it is not eligible.
- `*_start`, `*_end`: the evidence sentence's character offsets, for audit.

Weights are each concept's weight divided by the rubric total. An unsupported input (keyword
list, repetition, stuffing) has `supported` 0 and no scores: it is counted as "missing" for
every concept (it stays in recall) and is never eligible. The file holds no answer text and
no names. Scores are the application's stored similarity, rounded to 4 decimals.

The kit's own `score.py` assumes exactly four concepts, six authors per prompt and scores on
every row, and has no negation or input-note columns, so it would refuse or slightly differ
on some files. `scripts/m05_compare/` ports its logic with those three differences.

## Commands

Run where the answers and labels are kept (never commit real answers or labels). Install the
experiment dependencies first: `uv sync --group semantic --group experiments`.

```
cd backend
uv run python -m scripts.m05_compare.export --rubrics RUBRICS.json --dev-answers DEV.json \
    --answers DEV.json --split DEV --out export_dev.csv --manifest export_dev.manifest.json
uv run python -m scripts.m05_compare.labels join export_dev.csv labels_dev.csv --out joined_dev.csv
uv run python -m scripts.m05_compare.labels agree primary.csv second.csv
uv run python -m scripts.m05_compare.score dev joined_dev.csv --lock lock.json \
    --report dev_report.json --data-kind real
```

Only after the protocol is signed off and the lock is reviewed, once:

```
uv run python -m scripts.m05_compare.export ... --answers TEST.json --split TEST \
    --expect-vocabulary <vocabulary_sha256 from the DEV manifest> --out export_test.csv ...
uv run python -m scripts.m05_compare.score test joined_test.csv --lock lock.json \
    --report final_report.json --data-kind real --frozen
```

No command overwrites a file. The TEST run refuses a changed scoring script, a data kind that
differs from the lock, and any response, author, prompt or family that also appears in DEV.
`--protocol` enforces the D24.1 design (18 DEV / 12 TEST prompts, half per subject, six
distinct authors per prompt, four concepts); without it the checks are reported only.

## What the scorer reports

- Thresholds chosen on DEV only. E1 grid: ordered pairs 0.05 to 0.95 in 0.05 steps (171
  pairs). E2 grid: low {0.35, 0.45, 0.55} x high {0.60, 0.70, 0.80}. Among pairs with
  precision at least 0.80: highest F1, then higher eligibility, then higher high, then lower
  low. If no pair qualifies, the best pair is reported with `qualified: false` (descriptive
  only; the index stays off).
- TP, FP, FN, TN, precision, recall, F1 (positive reference = label 2, positive prediction =
  detected; uncertain counts as not detected), eligibility, eligible-subset precision,
  coverage MAE in points (eligible answers only), quadratic weighted kappa, and the 3 x 3
  table (reference 0, 1, 2 by missing, uncertain, detected). Overall and per subject. A zero
  denominator gives `null`, never 0.
- E3: MiniLM again without the uncertainty abstention (more than 25 % uncertain), everything
  else unchanged.
- TEST only: a family bootstrap (seed 2027, 1,000 draws, identical draws for both methods)
  for the F1 difference and each method's MAE, and the NFR-12 conditions (precision 0.80,
  recall 0.60, eligibility 0.60, qualified DEV settings, D24.1 design). Synthetic data can
  never meet them.
- `labels agree`: exact agreement, quadratic weighted kappa and the table between two
  markers. Undefined when either side uses one category.

## Not built yet

- E4 robustness pairs (negation, changed numbers, repetition, irrelevance, copying,
  paraphrase) by category.
- An automatic manifest check of the model files against a stored list.
- A protocol sign-off record. Consent, independent labelling and a one-time TEST run are
  procedures the code cannot enforce by itself.
