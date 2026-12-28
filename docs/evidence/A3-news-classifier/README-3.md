# Third news classifier: 1,950 Pakistani headlines and a clearer PAKISTAN rule

27 Dec 2026. Plan and locked files: `PLAN-3.md`. Training: `training-3.json`. Test: `results-3.json`. Run once.

**Test:** 150 new headlines from January to March 2021, drawn at random and labelled by Ahmed from title and excerpt, without seeing any model answer.
Labels received 27 Dec 2026, 22:10 PKT, after the model was locked (labels file SHA-256 `996fa258...8bbbce8e`).

| | Keyword rules | First model | Second model | Third model |
|---|---:|---:|---:|---:|
| Category suggested | 11 | 11 | 56 | 90 |
| Right | 4 | 3 | 46 | 67 |
| Right of suggested | 36% | 27% | 82% | 74% |
| Right of the 110 relevant items | 4% | 3% | 42% | 61% |
| Held as unsure | 139 | 139 | 76 | 19 |
| Called not relevant (right) | 0 | 0 | 18 (18) | 41 (35) |

Third minus second: 21 more right, 95% interval 13 to 30. Both conditions in the plan are met, so the third model may replace the second, if Ahmed agrees.

## By category: right of suggested, and how many Ahmed labelled
| | Labelled | Second model | Third model |
|---|---:|---:|---:|
| Governance | 46 | 13 of 15 | 25 of 31 |
| Economy | 21 | 10 of 11 | 14 of 15 |
| Pakistan | 21 | 8 of 9 | 11 of 13 |
| International | 17 | 13 of 18 | 15 of 23 |
| Environment | 4 | 2 of 2 | 2 of 2 |
| Science and technology | 1 | 0 of 1 | 0 of 6 |

## What it does not show
- **The third model gives more answers and is wrong more often** (23 wrong suggestions against 10). The admin has to correct those.
- It called 6 relevant items not relevant. The app holds these for the admin, so none is lost.
- Science and technology and Environment have too few items to judge. All six Science suggestions were wrong.
- PAKISTAN rose for the second model too (0 of 2 on the first 150 items, 8 of 9 here), so part of the rise comes from the clearer rule Ahmed labelled with, not from training.
- One file, mostly Dawn's style, 2021. Other sources and years were not tested. One person labelled the test. 1,800 of the training labels were made by an AI
  (Claude), and no person has checked them.
- The permission for the headlines is unclear (PLAN-2.md). It must be settled before any public or commercial release.
- These 150 items are now used. A later change needs new labelled items to claim a tested result.
- NFR-13 stays Blocked.
