# A trained news classifier for M07

> **The app now uses the third model, not the one on this page.** On 27 Dec 2026 two more models were trained on Pakistani headlines. The third one suggested a
> category for 90 of 150 new headlines labelled by Ahmed and was right in 67; the model below suggested 11 and was right in 3. Start with `README-3.md`
> (result) and `PLAN-3.md` (data, limits, locked files). `PLAN-2.md` and `README-2.md` cover the second model. This page stays as the record of the first.

27 Dec 2026, branch `feat/M07-news-classifier`. Requirements: FR-038 and FR-039; NFR-13 stays Blocked. Decision D39. The plan
(`PLAN.md`) was committed before the datasets were downloaded, and the model was locked in Git (9d4099f) before the tests.

## Result
**The model beat the keyword rules on both tests, so it is connected to the import behind a setting that is off by default.** The gain on our
own kind of news is real but small: of 100 items it suggested 12 categories (10 matched the AI labels) where the rules suggested 1. **88 of 100 still go
to the admin with no suggestion.** An admin approves every item either way.

| 100 Dawn stories, AI labels | Keyword rules | Trained model |
|---|---:|---:|
| Categories suggested | 1 | 12 |
| Matched the label | 1 | 10 |
| Did not match | 0 | 2 |
| Held for the admin | 99 | 88 |

## What it is
Each item's title and short excerpt go through the project's frozen MiniLM sentence model. A logistic regression on top gives a chance for each of
five categories and "not relevant". MiniLM itself was not trained or fine-tuned. Under 90% confidence the item is held.

## Data
- Misra, R. *News Category Dataset* (HuffPost, 2012 to 2022), CC BY 4.0, https://www.kaggle.com/datasets/rmisra/news-category-dataset. File used:
  `data.json` from https://huggingface.co/datasets/heegyu/news-category-dataset (SHA-256 `2cfc51fa...a4a065`).
- Petukhova, A. and Fachada, N. *MN-DS: A Multilabeled News Dataset for News Articles Hierarchical Classification*, CC BY 4.0,
  https://doi.org/10.5281/zenodo.7394851 (SHA-256 `ce71a92b...9ddd5f`).

We changed both: a subset of items, labels mapped to ours, text cut to 300 characters. Licences, rejected datasets and the label mapping are in `PLAN.md`.
Datasets, labels and the model file are not in Git.

| | ECONOMY | ENVIRONMENT | SCIENCE_TECH | GOVERNANCE | INTERNATIONAL | NOT_RELEVANT | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev, huffpost | 2425 | 2391 | 2443 | 2383 | 2410 | 2389 | 14441 |
| dev, mnds | 892 | 481 | 650 | 896 | 738 | 2247 | 5904 |
| test, huffpost | 575 | 609 | 557 | 617 | 590 | 611 | 3559 |
| test, mnds | 211 | 119 | 150 | 204 | 162 | 559 | 1405 |

25,309 items in 24,349 story groups (largest 50). No group is in both parts. Counts and all candidate scores: `training.json`.

## Choosing the model (development items only)
Each candidate was trained on one source and scored on the other, both ways, because the app's news comes from neither.

| Candidate | Best C | Macro-F1, mean of both directions |
|---|---:|---:|
| TF-IDF, words and word pairs | 1.0 | 0.449 |
| **MiniLM vectors** | 0.3 | **0.545** |

MiniLM won by more than the 0.02 the plan asks for. No confidence limit reached 80% right on a new source (79.9% at 0.90), so the plan's fallback, 0.90, applies.
The best C is the lowest one in the grid, so a lower one might do better. It was not tried.

## Tests, run once
### Public test: 4,964 items, against the datasets' own labels

| | Keyword rules | Model, as the app shows it | Model, top answer with no limit (diagnosis) |
|---|---:|---:|---:|
| Categories suggested | 192 | 637 | 3927 |
| Right | 146 | 596 | 2826 |
| Wrong | 46 | 41 | 1101 |
| Right, of those suggested | 76% | 94% | 72% |
| Right, of all relevant items | 4% | 16% | 74% |
| Held for the admin, no answer | 4772 | 4256 | 0 |
| Called not relevant | 0 | 71 | 1037 |
| Macro-F1 | 0.06 | 0.24 | 0.73 |
| Relevant: precision / recall | 96% / 5% | 98% / 16% | 91% / 94% |

Right categories, model minus rules: **450 more** (95% interval 399 to 502, resampling whole stories).

| Category | Labelled | Rules: right / given | Model: right / given | Model precision | Model recall | Model F1 | Top answer F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| PAKISTAN | 0 | 0 / 0 | 0 / 0 | - | - | - | - |
| INTERNATIONAL | 752 | 8 / 15 | 121 / 126 | 96% | 16% | 0.28 | 0.77 |
| ECONOMY | 786 | 15 / 16 | 128 / 136 | 94% | 16% | 0.28 | 0.70 |
| ENVIRONMENT | 728 | 91 / 113 | 140 / 160 | 88% | 19% | 0.32 | 0.77 |
| SCIENCE_TECH | 707 | 3 / 4 | 90 / 98 | 92% | 13% | 0.22 | 0.70 |
| GOVERNANCE | 821 | 29 / 44 | 117 / 117 | 100% | 14% | 0.25 | 0.71 |
| NOT_RELEVANT | 1170 | 0 / 0 | 69 / 71 | 97% | 6% | 0.11 | 0.73 |

### Our 100 items, against AI labels (agreement, not accuracy)

| | Keyword rules | Model, as the app shows it | Model, top answer with no limit (diagnosis) |
|---|---:|---:|---:|
| Categories suggested | 1 | 12 | 93 |
| Right | 1 | 10 | 46 |
| Wrong | 0 | 2 | 47 |
| Right, of those suggested | 100% | 83% | 50% |
| Right, of all relevant items | 1% | 13% | 58% |
| Held for the admin, no answer | 99 | 88 | 0 |
| Called not relevant | 0 | 0 | 7 |
| Macro-F1 | 0.05 | 0.12 | 0.51 |
| Relevant: precision / recall | 100% / 1% | 100% / 15% | 85% / 100% |

Right categories, model minus rules: **9 more** (95% interval 2 to 18, resampling whole stories).

| Category | Labelled | Rules: right / given | Model: right / given | Model precision | Model recall | Model F1 | Top answer F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| PAKISTAN | 11 | 0 / 0 | 0 / 0 | - | 0% | 0.00 | 0.00 |
| INTERNATIONAL | 36 | 0 / 0 | 8 / 10 | 80% | 22% | 0.35 | 0.59 |
| ECONOMY | 6 | 0 / 0 | 0 / 0 | - | 0% | 0.00 | 0.75 |
| ENVIRONMENT | 4 | 0 / 0 | 1 / 1 | 100% | 25% | 0.40 | 0.61 |
| SCIENCE_TECH | 5 | 1 / 1 | 0 / 0 | - | 0% | 0.00 | 0.80 |
| GOVERNANCE | 17 | 0 / 0 | 1 / 1 | 100% | 6% | 0.11 | 0.30 |
| NOT_RELEVANT | 21 | 0 / 0 | 0 / 0 | - | 0% | 0.00 | 0.50 |

## What the numbers mean
- **The public test is the easier one.** Its items come from the same two sources as the training items. The 100 Dawn stories come from
  a source the model never saw, and there the top answer alone matches the label for 46 of 79 relevant items, against 74% on the public test.
- **AI labels are not the truth.** They were made by Claude and nobody has checked them. The texts are short descriptions, not Dawn's headlines.
  Claude had read these 100 items and labels before writing the plan. They were not used for training or for any choice.
- **The gain on the 100 is narrow.** 8 of the 10 matches are INTERNATIONAL, and five of those are about Gaza (two story groups).
- **PAKISTAN cannot be learned** from data we may use. Both wrong suggestions are Pakistani stories called INTERNATIONAL. They got past the
  safeguard because the dictionary has no "Waziristan" and matches "Pakistan" but not "Pakistani". Fixing that now would be tuning on
  the test, so it is left as a follow-up that needs new test items.
- GOVERNANCE was learned mostly from American politics: with no limit it finds only 4 of the 17 labelled items.
- **"Not relevant" was never said** on the 100 items at 90% confidence. In practice the admin still decides relevance.
- The 90% limit is strict. A lower one would suggest more and be wrong more often. It must not be changed on these two tests, because they have been used.

## In the app
- Off by default. To turn it on: `NEWS_CLASSIFIER_ENABLED=true` and `SEMANTIC_MODEL_ENABLED=true`, with the model at
  `backend/storage/models/news-classifier.npz`. If the setting is off, or the model is missing or fails, the keyword rules sort the news.
- Speed on Ahmed's Mac: 0.1 s for 100 of our items, 0.5 s for 100 items of 600 characters. The first import after a start took 24 s while other work
  was running, because MiniLM has to load. The import runs in the background.

## Run it again
```
uv sync --group experiments --group semantic
uv run python -m scripts.m07_classifier.train prepare --huffpost data.json --mnds MN-DS-news-classification.csv --work DIR
uv run python -m scripts.m07_classifier.train candidate --work DIR --which tfidf
uv run python -m scripts.m07_classifier.train candidate --work DIR --which minilm
uv run python -m scripts.m07_classifier.train choose --work DIR
```
`evaluate` refuses to run when its output folder exists.
