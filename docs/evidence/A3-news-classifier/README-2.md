# Second news classifier: trained on Pakistani headlines

27 Dec 2026. Plan, data and locked files: `PLAN-2.md`. Training: `training-2.json`. Test: `results-2.json`. Run once.

**Test:** 150 headlines from January to March 2021, drawn at random and labelled by Ahmed from title and excerpt, without seeing any model
answer. Labels received 27 Dec 2026, 21:31 PKT, after the model was locked (labels file SHA-256 `34a8c7d8...c25eaae`).

| | Keyword rules | First model | Second model |
|---|---:|---:|---:|
| Category suggested | 10 | 13 | 50 |
| Right | 4 | 7 | 40 |
| Right of suggested | 40% | 54% | 80% |
| Right of the 116 relevant items | 3% | 6% | 34% |
| Held as unsure | 140 | 136 | 84 |
| Called not relevant (right) | 0 | 1 (1) | 16 (16) |

Second minus first: 33 more right, 95% interval 23 to 43. Both conditions in the plan are met, so the second model may replace the first, if Ahmed
agrees.

## By category, second model
| | Labelled | Suggested | Right |
|---|---:|---:|---:|
| Governance | 41 | 18 | 17 |
| Economy | 23 | 12 | 12 |
| International | 19 | 12 | 8 |
| Science and technology | 8 | 3 | 2 |
| Environment | 2 | 3 | 1 |
| Pakistan | 23 | 2 | **0** |

## What it does not show
- **PAKISTAN is still weak.** None of the 23 was suggested correctly: 19 were held, 3 were called International and 1 Environment.
- 150 items from one file, mostly Dawn's style, 2021. Environment and science have too few items to judge. Other sources and years were not tested.
- One person labelled the test. The training labels were made by an AI (Claude), and no person has checked them.
- The permission for the training headlines is unclear (PLAN-2.md). It must be settled before any public or commercial release.
- These 150 items are now used. A later change needs new labelled items to claim a tested result.
- NFR-13 stays Blocked.
