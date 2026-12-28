# M08 retrieval comparison: MiniLM search against a BM25 baseline (A1.16)

SRS section 6.8 (Table 131 retrieval queries, Table 132 E5, the Recall@5 definition), FR-045,
plan section 5 ("compare cosine retrieval with BM25 on the same published snapshot; tune only
on 20 development queries"). The tool measures; it never changes the application. The
retrieval threshold stays **0.45** (`retrieval.DEFAULT_THRESHOLD`) until Ahmed decides
otherwise, and nothing here runs inside the API or the worker.

**Development split only.** The tool refuses query rows whose split is not `DEV` and any path
through a `TEST` or `private-do-not-open` folder. A held-out run is a later, separate step,
after the notes and labels are reviewed and the configuration is frozen.

**No reviewed data exists yet.** The D21 kit's 24 notes and 20 DEV questions are drafts that no
person has reviewed. Every number from them is *development output on draft data*, not
evidence of retrieval quality. The drafts are not in Git; the repository holds only a synthetic
fixture for the tests.

## What is compared, and why it is fair

The notes are published into a new, empty MongoDB database (its name must end in `_scratch`),
indexed by the application's own `retrieval.sync()` and searched by its own
`retrieval.search()`, the same call the assistant (API-25) makes. All three systems see the
same published snapshot, the same filtered pool and return at most five distinct notes.

| | `minilm` | `bm25-note` | `bm25-chunk` |
|---|---|---|---|
| Units | the app's chunks (spaCy sentences, 180-token windows, one-sentence overlap) | whole note bodies, as the D21 kit | the app's chunks |
| Score of a note | best chunk cosine (frozen `all-MiniLM-L6-v2`) | BM25 of the note | best chunk BM25 |
| Pool | the app's filter (`status` PUBLISHED, not VIDEO, with text) and scope | same | same |
| Threshold | run once per value, by the app | applied to the ranked list | same |
| Grid | 0.00 to 0.90 in 0.05 steps (includes 0.45) | 0, 1, 2, 3, 4, 5, 6, 8, 10, 12 (the kit's sweep) | same |

BM25 (`scripts/m08_compare/bm25.py`) is the D21 kit's formula: k1 = 1.5, b = 0.75, positive IDF
`log(1 + (N - df + 0.5) / (df + 0.5))` over the filtered pool, case-folded letter and digit
tokens, ties by key, a note with no shared word never returned. The port reproduces all 200
stored rows of the kit's `results/bm25_detail.csv` exactly (checked without running the kit's
scripts). Cosine and BM25 scores are on different scales: a BM25 cut-off says nothing about a
cosine one, and the IDF changes with the pool, so BM25 cut-offs also differ between scopes.

Scopes: `topic` is the assistant's own filter (the selected topic). `subject` and `all` widen
the pool with notes from the same subject or from everything, because a topic holds only a few
notes (four at most in the kit), where returning everything already finds every relevant note.

## Measures (`scripts/m08_compare/metrics.py`)

- **Recall@5**: relevant IDs returned / all relevant IDs, averaged over answerable queries (the
  SRS definition).
- **MRR@5**: 1 / rank of the first relevant ID in the top five, 0 if none, same denominator.
- **Rejection**: unsupported queries that got no result / all unsupported queries.
- **False refusal**: answerable queries that got no result / all answerable queries, so that a
  high rejection bought by refusing everything shows.
- **Source validity**: every result must be distinct, at most five and inside the published
  pool; any breach stops the run.
- Denominators (`n_answerable`, `n_unsupported`) and the largest pool are in every summary row.

The suggestion rule, written before any run: the highest mean of Recall@5 and rejection, then
the higher MRR@5, then the threshold closest to the app's current one (the lowest for BM25). It
weighs the few unsupported queries as much as all the answerable ones, so read its pick beside
the false-refusal column. It is a suggestion only; nothing in the app changes.

## Running it

From `backend/`, with the model installed (`uv sync --group semantic`); the model is loaded
directly, so `SEMANTIC_MODEL_ENABLED` is not read. Keep the data and the output folder outside
the repository unless they are synthetic.

```
MONGODB_URI=mongodb://localhost:27017/css_compass_m08cmp_scratch \
  uv run python -m scripts.m08_compare.run --notes <dev>/resources.json \
  --queries <dev>/retrieval_queries.csv --data-kind draft --out <new folder>
```

On Windows PowerShell set the variable first: `$env:MONGODB_URI="mongodb://localhost:27017/css_compass_m08cmp_scratch"`.

- `--data-kind`: `synthetic`, `draft` (unreviewed notes or labels) or `reviewed`. It chooses the
  notice printed and stored with the output.
- The database must not exist yet; it is dropped at the end (`--keep` leaves it).
- The output folder must not exist. It receives `summary.csv` (one row per system, scope and
  threshold), `detail.csv` (one row per query as well: returned keys, scores, per-query
  measures; IDs and numbers only, no note or query text) and `manifest.json` (notice, input file
  hashes, counts, app settings, model revision and file hashes, BM25 settings, grids,
  suggestions, a hash of the tool and of `services/retrieval.py`, commit).

Inputs use the D21 kit layout: notes JSON `{"resources": [{key, type, title, subject, topics,
body_markdown}]}` and queries CSV `query_id, family_id, split, subject, topic, query,
relevant_resource_keys, answerable` (keys separated by `;`). Every relevant key must be in the
query's subject and topic; the `answerable` flag must match.

## Tests

`backend/tests/test_m08_compare.py` runs on the synthetic fixture
(`data/fixtures/m08_retrieval_synthetic_notes.json`, `..._queries.csv`: 8 invented notes, 8
answerable and 3 unsupported queries) with a model-free encoder. They check the BM25 formula by
hand, the input rules (DEV only, no TEST or private folders, labels inside the topic, 1,000
characters), the measures and their denominators, the suggestion rule, that the `minilm` rows
equal a direct `retrieval.search` call, and the scratch-database and no-overwrite guards.
