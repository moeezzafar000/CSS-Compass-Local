# M08 refusal limit: tuning plan and result (D42)

The sections up to "Method" were committed (0f2a048, which became 16fbd7b when the branch was rebased onto PR 75) before any run; "Result" was added after.

The assistant (API-25) answers only when a note in the chosen topic has a passage whose cosine
similarity reaches `retrieval.DEFAULT_THRESHOLD`; below it, it refuses (NO_CONTEXT). The
25 December audit found the value 0.45 set from SRS 4.9.3 ("start at 0.45 for the spike")
but never tuned. This plan tunes it on one set of queries and checks it once on another.

## Data

- **Notes:** the 51 notes of the two approved demo batches (`2026-12-27-notes-mcqs-lectures`,
  36 notes; `2026-12-27-pa-01-pa-02-notes`, 15 notes). Ahmed approved them as batches on
  27 Dec 2026; no subject expert has checked them. Past papers are left out because the app
  does not search them (D35). The combined file is not in Git (the batch folders are
  ignored); its SHA-256 is `c27ed67405653eae90342a19702096d78bc41f93cc7542606cc4fac3011687d3`.
- **Queries and labels: written by an AI (Claude) on 28 Dec 2026**, from the notes, before
  any search was run. No person wrote or reviewed them. `docs/evidence/M08-refusal/build_queries.py`
  holds every query and label and builds the two files.
  - Answerable: two phrasings for each note (one close to its wording, one in a student's
    words), labelled with that note and, in two cases, a second note that also answers it.
  - Unsupported: 33 families of two phrasings each, asked inside a topic whose notes do not
    answer them. 27 are near the topic (for example the Simla Conference of 1945 in PA-01,
    compound interest in GSA-04, riba in ISL-04) and 6 are off-topic (a joke, a password reset).
  - A family's two phrasings always stay in the same split. Families are split into tuning
    (DEV) and final test (TEST) by alternating over a fixed SHA-256 order, separately for
    answerable and unsupported families, so the split does not depend on any score.
- **Tuning set** `tuning_queries.csv`: 86 queries (52 answerable, 34 unsupported), SHA-256
  `71b451103243eb11a88ce9867b79104d2518bf0cdb743ed32d0d489840d1660e`.
- **Test set** `heldout_queries.csv`: 82 queries (50 answerable, 32 unsupported), SHA-256
  `add6df3973221edb7fafd3ed2c37c90d1405dec9cf9fcd2f9fbe0aa5b3226d74`. Locked by this commit,
  before tuning.

These are not the SRS Table 131 queries (reviewer-selected labels). The D21 kit's 20 held-out
queries stay unopened for that later evaluation.

## Method

1. **Tuning** (`python -m scripts.m08_compare.run --data-kind ai-written`): the app's own
   `retrieval.sync()` and `retrieval.search()` on the tuning set, thresholds 0.00 to 0.90 in
   0.05 steps. The candidate is the `minilm` / `topic` suggestion by the rule fixed in PR 60
   (D25): the highest mean of Recall@5 and rejection, then the higher MRR@5, then the
   threshold closest to 0.45. The topic scope is the one the assistant uses.
2. **Test, once** (`python -m scripts.m08_compare.heldout`): the same search on the test set
   at two thresholds only, 0.45 and the candidate. The command refuses a file whose hash is not
   the one above.
3. **Adoption rule:** change the app's threshold to the candidate only if it differs from 0.45,
   its test score (mean of Recall@5 and rejection) is at least 0.05 higher than 0.45's, and
   its test false refusal rate is at most 0.25. Otherwise the app keeps 0.45 and the result is
   reported.

Results are called agreement with AI labels, never accuracy. The notes are short (51 notes, at
most nine in a topic), so a topic search returns most of the topic's notes once the threshold
is passed; the measure that matters here is the refusal decision.

## Result (28 Dec 2026)

Agreement with AI-written labels on approved notes, not a human-judged result.

**Tuning set** (86 queries, topic scope, app's own MiniLM search; `docs/evidence/M08-refusal/tuning_summary.csv`):

| Threshold | Recall@5 | Rejection | False refusal | Mean of Recall@5 and rejection |
|---|---|---|---|---|
| 0.30 | 1.00 | 0.44 (15/34) | 0.00 | 0.72 |
| 0.35 | 0.98 | 0.59 (20/34) | 0.02 (1/52) | 0.78 |
| 0.40 | 0.96 | 0.82 (28/34) | 0.04 (2/52) | 0.89 |
| **0.45** | 0.94 | 0.88 (30/34) | 0.06 (3/52) | **0.91** |
| 0.50 | 0.85 | 0.94 (32/34) | 0.15 (8/52) | 0.89 |
| 0.55 | 0.77 | 0.97 (33/34) | 0.23 (12/52) | 0.87 |
| 0.60 | 0.63 | 1.00 | 0.37 (19/52) | 0.82 |

The fixed rule picked **0.45**, the value the app already uses (MRR@5 equals Recall@5 here: when
the assistant answers, the relevant note is first).

**Test set, run once** (82 queries; `heldout_summary.csv`, `heldout_detail.csv`, `heldout_manifest.json`):
at 0.45, Recall@5 0.95, MRR@5 0.95, rejection 0.875 (28 of 32 unsupported refused), false refusal
0.04 (2 of 50 answerable refused), mean 0.91. Because the candidate is 0.45, the adoption rule
says **keep 0.45**; `DEFAULT_THRESHOLD` is unchanged.

What the misses look like (test set): both phrasings of the précis note (PC-01) were refused
(best score below 0.45 for a one-note topic). Four unsupported queries got an answer: the Radcliffe
boundary in PA-01 (scores 0.48 down to 0.46), why the State Bank raises rates in PA-05 (0.46),
and both phrasings of Pakistan–US relations in CA-02 (0.54, 0.49), where the notes discuss other
bilateral statements. On the tuning set the answered unsupported queries scored up to 0.59 (loss
and damage at COP27 against the climate notes), so no single threshold separates every case.

Not done here: BM25 was scored on the tuning set only (D25 tool) and was not taken to the test,
because the plan tests only the app's own search. The D21 kit's held-out queries remain unopened.
