# A1.6 evidence: topic ranking formula

Branch `fix/M06-topic-ranking-formula`, from `develop` at `95ce3ba` (A1.5 merged as #48).
Requirements: FR-033 (primary), FR-032 where it touches the ranking; tests FT-08, BRT-07, UT-08 (unchanged), API-22.
Decision D15. Module notes `docs/modules/M06.md`.
All data is synthetic (the seed's placeholder set, or made up inside the tests). The runs used throwaway databases
(`css_compass_a16before_test`, `css_compass_a16full_test`, `css_compass_a16_demo`), never `css_compass`. Nothing real was
imported.

| File | What it shows |
|------|---------------|
| `before-fix-backend.txt` | The new backend tests run against the **unfixed** `develop` code: 6 of 28 fail (the worked example, the age weights, the thin-data ranking, the paper weight field, the order key). 22 pass (the counting and inventory behaviour that must not change). |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4. |
| `frontend-after.txt` | Lint, format check, type check, all Vitest tests (299) and the production build. |
| `live-api-pakistan-affairs.txt` | The real API on the seed (papers 2021 to 2023): the topic in 2021 and 2023 has F 0.6667, R 0.7273, H **0.6848**. |
| `browser-trends-small-inventory.jpg` | The real trends screen for the same data: ranked, with the warning and the numbers behind each score (the warning heading read "Small inventory" then; it was renamed "Coverage warning" afterwards, and the Vitest tests cover the final text). |

## Audited defect

SRS 5.1.5 (Algorithm 5.5) and Appendix I.4 weight each paper by `1 / (1 + latest year - paper year)`. The code weighted
papers 1..N by position, so the worked example (papers 2023, 2024, 2025, topic in 2023 and 2025) scored 0.6667 instead of
0.6848. The ranking was also withheld below 5 papers, where the SRS shows it with a warning.

## What changed

1. Recency uses the SRS weights. `H = 0.7 F + 0.3 R` is computed with exact fractions and rounded to 4 places only for
   display, so equal topics tie exactly.
2. Order: H, then paper count, then topic code (then topic id, only to make the order total).
3. Below 5 papers the topics are ranked and the warning is shown (`enough_data` false, `message`, `limitations`, a
   "Coverage warning" on the screen). An empty inventory gives no ranking, as before.
4. API-22 additive fields: `items[].frequency`, `recency`, `last_year`, `papers[].weight`. `rank` and `score` are no longer
   null. Rule version `M06-R2`.
5. The screen shows rank, the score and its parts for each topic, and how the weights work.

## Kept as it was (A1.5)

Years present and missing, the paper inventory, the source questions behind each topic, the once-per-paper rule, the
published-only filter, the two-published-versions rule. Their tests pass unchanged except where a `weight` field was added.

## Limits that remain

- Tag-only past-paper records were not touched (SP-01 awaits Ahmed's decision). No real data was imported.
- MongoDB 6.0.4 only; 8.0 is not installed on this Mac (CI runs 6.0).
- A tie on H with a different paper count did not turn up when searching every combination of papers for inventories of
  5 to 10 papers, so the count tie-break is tested on the sort key (`order_key`), not through the API.
- BRT-07's wording ("coverage warning and observed counts only") is read as: counts always shown, nothing claimed beyond
  history. If Ahmed reads it as "no ranking below 5 papers", the change is to the single `enough` check in
  `services/trends.py` and the frontend, but that would contradict Algorithm 5.5 step 06 and Appendix I.4.
- The "freeze 2016-22 and compare with 2023-25" evaluation in the plan is not built; there is no real dataset.
