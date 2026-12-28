# Plan: a small trained news classifier for M07

Written and committed on 27 Dec 2026, before any dataset was downloaded and before any model was trained. Changes made
after this point are listed at the end with the reason.

## Question
Can a small model, trained on public labelled news, sort more items correctly than the keyword rules
(`services/news_categories.py`), without giving the admin many wrong suggestions?

The app needs two answers per item: relevant to CSS current affairs or not, and one of six categories. An admin still
approves every item, whatever the model says.

## Data
| Set | Licence, as stated by its author | Use |
|---|---|---|
| News Category Dataset (HuffPost, 2012 to 2022; Misra) | CC BY 4.0 (Kaggle page) | training, model choice, public test |
| MN-DS (10,917 articles from 2019, labelled by hand; Petukhova and Fachada, Zenodo 7394851) | CC BY 4.0 (Zenodo record) | training, model choice, public test |
| Our 100 DEV items with AI labels (Dawn stories, January 2025) | project file | **second test only, never training** |

Rejected:
- *Pakistan News Headlines* (Kaggle, mirrored on opendata.com.pk): the mirror says ODbL, but the original page says
  "Data files © Original Authors", so there is no clear licence.
- *Pairwise Duplicate News Dataset* (Mendeley, CC BY 4.0): its text comes from Dawn, Express Tribune and others, and
  the record itself says third-party content may need further permission. Dawn's terms ask for written permission, which the project
  does not have.
- *AG News*: the licence is given as "unknown".

A CC BY licence covers what the dataset's author can license. The headlines still belong to their publishers, so no
dataset text goes into Git, the app or the report.

## Labels
One model with six answers: ECONOMY, ENVIRONMENT, SCIENCE_TECH, GOVERNANCE, INTERNATIONAL and NOT_RELEVANT.

| Ours | HuffPost section | MN-DS topic |
|---|---|---|
| ECONOMY | BUSINESS | economy, business and finance; labour |
| ENVIRONMENT | ENVIRONMENT, GREEN | environment |
| SCIENCE_TECH | SCIENCE, TECH | science and technology |
| GOVERNANCE | POLITICS | politics except international relations; law and justice, not crime |
| INTERNATIONAL | WORLD NEWS, THE WORLDPOST, WORLDPOST | international relations; conflict, war and peace |
| NOT_RELEVANT | SPORTS, ENTERTAINMENT, COMEDY, STYLE, STYLE & BEAUTY, FOOD & DRINK, TASTE, TRAVEL, WEDDINGS, DIVORCE, PARENTING, PARENTS, HOME & LIVING, WELLNESS, HEALTHY LIVING, WEIRD NEWS, CRIME | sport; arts and entertainment; lifestyle; human interest; crime; accidents and disasters |

- **PAKISTAN has no permitted match**, so the model cannot learn it. Only the keyword rules may suggest PAKISTAN. When the
  model says INTERNATIONAL and the text holds a word from the PAKISTAN dictionary, the item is held for the admin,
  because to these datasets Pakistan is always foreign news.
- **Left out, no good match:** general or mixed sections (IMPACT, U.S. NEWS, MEDIA, EDUCATION, COLLEGE, RELIGION, MONEY, GOOD NEWS,
  FIFTY, WOMEN, the "Voices" sections, arts sections) and MN-DS health, education, religion, society and weather.
- These are topic labels chosen by editors and researchers. Nobody labelled them for CSS relevance; "not relevant" is our reading of
  the topic. GOVERNANCE is mostly American politics.

## Text
Title, a full stop, then the excerpt, cut by the app's own `news_feed.excerpt` (300 characters), as at import. For MN-DS
the excerpt is the start of the article.

## Split
1. At most 3,000 items per answer from HuffPost, drawn with seed 20261227. All mapped MN-DS items.
2. Near-duplicates are grouped first: same normalised title, or TF-IDF cosine of at least 0.6. A group never crosses a split.
3. 20% of the groups, by hash of the group, are the public test. The other 80% are development.

## Candidates
Both use scikit-learn logistic regression with balanced classes, C in {0.3, 1, 3, 10}.
- **A:** TF-IDF of single words and word pairs.
- **B:** the project's frozen MiniLM sentence vectors.

## Choosing
The app's news will come from neither dataset, so the choice rewards carrying over to a new source: train on HuffPost development
items and score MN-DS development items, then the other way round. The score is macro-F1 over the six answers, averaged over the two
directions. Best C per candidate. A wins unless B is better by 0.02 or more, because A is faster and needs no extra model.

**Confidence limit:** on the same two sets of predictions, the lowest limit from 0.30 to 0.90 (steps of 0.05) at which at least 80% of
the suggested categories are right. Below it the item is held. If no limit reaches 80%, use 0.90. The winner is then refitted on all
development items.

## Tests, each run once, after the model file is locked by its SHA-256
1. **Public test**: against the datasets' own labels.
2. **Our 100 items**: against AI labels. This is agreement, not accuracy. The person writing this plan (Claude) had already read the
   100 items and their labels, because they came with the task. They are not used for training, choices or limits.

The keyword rules run on the same items. Reported for both: suggestions given, right, wrong, held; per-category counts,
precision, recall and F1; relevant or not. Intervals come from 2,000 bootstrap draws of whole story groups.

## Rule for connecting it to the app
On **both** tests the model must:
1. give more right categories than the rules, with the 95% interval of the difference above 0; and
2. be right in at least 70% of the categories it suggests.

Otherwise the keyword rules stay and the model is not connected. The setting is off by default either way.

NFR-13 stays Blocked whatever happens: it asks for at least 100 later held-out items with human labels.

## Changes after the first commit
Made on 27 Dec 2026, after training on development items and before either test was run:
- **Clarified, two views of the model.** "With the limit" is what the app would show, and the connecting rule uses only this view.
  "Top answer" ignores the limit and is for diagnosis. Per-category precision, recall and F1 are given for both.
- **Clarified, relevance.** In the "top answer" view an item counts as relevant when the top answer is one of the categories. For the rules
  it counts as relevant when they suggest a category, as in PR 68.
- **Clarified, items too long for MiniLM** (possible only in non-Latin scripts) are sorted by the keyword rules.

**Locked before the tests:** MiniLM with logistic regression, C 0.3, confidence limit 0.90, trained on 20,345 development items.
`model.npz` SHA-256 `7d373126f71aba7c319744f3ff0cf50293842c3eabd0579291ed9922ca0872f9`.
