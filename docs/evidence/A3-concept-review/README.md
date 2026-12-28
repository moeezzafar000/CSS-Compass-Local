# Missed point to note, and "Review this concept" (M05 + M04, decision D40)

28 Dec 2026, branch `feat/M05-missed-point-notes` from `develop` at 188cb05. MongoDB 6.0.4 on Ahmed's Mac.

## What was there before

- A rubric concept could already carry `resource_ids`, the admin rubric form could already pick them, and the result
  page already showed a concept's published notes or "no resource available" (FR-030).
- No rubric had any link: the demo rubrics come from `data/fixtures/rubrics.json`, which could only take raw ids.
- Study next (API-20) ignored written answers on purpose (rule M04-R1, decision D3). There was no "Review this concept".

## What changed

1. **Links in the rubric fixture, by key.** A concept lists resource keys under `resources`; the seed stores their stable
   ids. Real notes live in the approved content batches (not in Git) and have the same stable ids, so a fixture can name
   them. `scripts.load_content` prints how many linked points reach a published note and lists every link that reaches
   nothing published.
2. **"Review these concepts" on Study next.** API-20 returns `concept_reviews`, separate from `items`: each point not
   detected in the student's latest written answer to a question, with the published notes the frozen rubric links to
   it, or "No approved note covers this point yet". The topic suggestions do not change.
3. **The saved record keeps it** (`recommendation_snapshots`, schema 2), by reference only.

## Which notes each point links to

Matched by Claude from the titles and text of the approved notes. **No subject expert checked these matches.** A point
with no clearly fitting note has no link, so the student is told no note exists rather than sent to a loose match.
Placeholder notes (`RES-PA-NOTE`, `RES-CA-NOTE`) are listed for development and are withdrawn in the demo.

| Question | Point | Notes |
|---|---|---|
| Lahore Resolution | c1 separate Muslim-majority states | The Lahore Resolution of 1940 |
| | c2 1940 session at Lahore | The Lahore Resolution of 1940 |
| | c3 safeguards to self-determination | From safeguards to self-determination, 1906–1940; The Lahore Resolution of 1940 |
| | c4 mass mobilisation before 1947 | How the Muslim League won mass support, 1937–1946 |
| Constitution of 1973 | c1 federal parliamentary system | Who can legislate in Pakistan?; How the Council of Common Interests works |
| | c2 bicameral legislature | none |
| | c3 rights and independent judiciary | none |
| | c4 Islamic provisions and amendments | The Objectives Resolution of 1949; Reading a constitutional amendment |
| Foreign policy | c3 China and the Muslim world | Pakistan–China cooperation through the Gwadar example |
| | c1, c2, c4 | none |
| Global slowdown | c1 lower export demand | Why a trade deficit can coexist with a current account surplus |
| | c2 remittances and external financing | Why a trade deficit can coexist with a current account surplus |
| | c3 exchange rate and reserves | Exchange rates and the rupee cost of imports |
| | c4 export diversification | none |
| Regional organisations | c1 trade and connectivity | Regional connectivity and Afghanistan in Pakistan–China diplomacy |
| | c2, c3 | placeholder note only, so none in the demo |
| | c4 | none |
| Climate change | c1 floods, heatwaves, drought | Pakistan's climate investment needs and adaptation finance |
| | c2 glacier melt and water stress | Water insecurity and land use in Pakistan |
| | c3 agriculture and livelihoods | Water insecurity and land use in Pakistan; How emergency cash transfers respond to shocks |
| | c4 adaptation, early warning, finance | Pakistan's climate investment needs and adaptation finance |

Loader report on the demo data (`css_compass_m05links_demo`, real batches): `Concept links: 15 of 17 linked points
reach a published note.` The six links it lists as not published are the two withdrawn placeholder notes.

## One real run

`check.py` (in this folder) on a throwaway demo database: guarded reset, the four approved content batches, the real
MiniLM model (`SEMANTIC_MODEL_ENABLED=true`), one worker cycle. The student answer is **synthetic**, written for this
check (two sentences on the Lahore Resolution), not a student's. Output without ids: `run.json`.

- Result page: c1 and c2 detected; c3 and c4 not detected, each with its notes. Mark null, no coverage figure
  (validation pending), as before.
- Study next: cold start (a written answer has no mark), 3 topic suggestions as before, and 2 "Review these concepts"
  entries, c3 and c4, with the notes above.
- Saved record: schema 2 with both entries.

## Tests

- New: `backend/tests/api/test_concept_reviews.py` (13), 2 in `test_seed.py`, 1 in `test_load_content.py`,
  `frontend/src/features/recommendations/ConceptReviews.test.tsx` (3).
- The full backend and frontend results are in the PR description.

## Limits

- Only `not_detected` counts; `uncertain` points are not suggested.
- At most 5 entries, newest answer first; there is no dismiss button for them.
- The contracts doc does not list `concept_reviews` or schema 2 of the record yet.
- MongoDB 8.0 not run. No screenshot of the new section was taken.
