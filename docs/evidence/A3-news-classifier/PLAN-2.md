# Plan 2: train the news classifier on Pakistani news

Written and committed on 27 Dec 2026, after the new datasets were downloaded and looked at, and before any item was labelled or
any model was trained. Changes made after this point are listed at the end with the reason.

## Why
The first classifier (PLAN.md, README.md) learned from American and world news. It cannot answer PAKISTAN, and the two wrong
suggestions it made on our 100 items were Pakistani stories called INTERNATIONAL. Ahmed approved these datasets on 27 Dec 2026,
knowing that the permission for the first one is unclear.

## Data
| Set | Permission | Use |
|---|---|---|
| Pakistan News Headlines (26,706 rows, 1 Jan 2020 to 11 Mar 2021; opendata.com.pk, first published on Kaggle) | **Unclear.** The mirror says ODbL; the original page says "Data files © Original Authors". Most stories look like Dawn's | labelled training sample, weak training, test |
| New York Times front pages (31,034 stories, 1996 to 2006; Boydstun 2013, Comparative Agendas Project) | Free, attributed, non-commercial use | training |
| Wikipedia Current Events (daily pages, 2012 to 2026) | CC BY-SA | training |
| HuffPost and MN-DS, development part only | CC BY 4.0 | training, as before |

No dataset text goes into Git, the app or the report. A model trained on these is for this student project only; the permission must be
settled before any public or commercial release.

## Labels
Seven answers: the six app categories and NOT_RELEVANT, with the definitions of the project's labelling sheet (relevant = a
credible CSS current-affairs question could be asked about it; PAKISTAN = other nationally consequential Pakistani social or domestic
affairs, when no other category is the main issue).

**Reading rules for headlines** (written before the first label; the person gets the same ones). They settle what the definitions leave open:
- News with weight for all of Pakistan or a province that is not mainly about another category is PAKISTAN: attacks, health and Covid-19 policy, schools,
  minorities, disasters. One street, hospital, accident or ordinary crime is NOT_RELEVANT.
- Courts, parliament, elections, party politics and accountability are GOVERNANCE, also when they are another country's own. Relations between countries, wars
  and serious events abroad are INTERNATIONAL.
- Prices, energy supply, budgets, markets and business are ECONOMY. Water, floods, wildlife, smog and climate are ENVIRONMENT. Medical research,
  vaccines and digital services are SCIENCE_TECH.
- Sport, entertainment, lifestyle, books and children's pages are NOT_RELEVANT.

1. **600 Pakistani items labelled by an AI (Claude)** from title and excerpt only: 400 drawn at random and 200 drawn from items that the first
   model's top answer puts in ECONOMY, ENVIRONMENT or SCIENCE_TECH, because those are rare. All from 2020. No person has checked them.
2. **Weak labels from sections** of the same file, 2020 only: Business is ECONOMY, Sport is NOT_RELEVANT, World is INTERNATIONAL, Tech is
   SCIENCE_TECH. "Pakistan" and "Newspaper" do not say the topic, so they give no label.
3. **New York Times topics:** 1, 5, 15, 18 ECONOMY; 7 ENVIRONMENT; 17 SCIENCE_TECH; 2, 20 and 1204 GOVERNANCE; 19, 1619 and 1620
   INTERNATIONAL; 23, 26, 27, 29, 30 NOT_RELEVANT. The rest are left out.
4. **Wikipedia headings:** business ECONOMY; science SCIENCE_TECH; politics GOVERNANCE; international relations and armed conflicts
   INTERNATIONAL; disasters, sport and arts NOT_RELEVANT. Law and crime, and health and environment, mix our categories and are left out. A conflict line that
   mentions Pakistan and no other country from a short list is PAKISTAN; one that mentions both is left out.
5. HuffPost and MN-DS as in PLAN.md. At most 3,000 items per answer from each public source.

## Test: 150 items labelled by a person
- Drawn at random from the headlines file, **January to March 2021 only**, so they are later than every Pakistani training item. No
  selection by section or by any model's answer. Items without an excerpt are left out, and so is any item that is a near-duplicate of a
  training item or of another test item (same normalised title, or TF-IDF cosine of at least 0.6).
- **Ahmed labels them** from title and excerpt, without seeing any model answer. The new model is locked by its SHA-256 before the
  labels are opened. The person writing this plan does not label them or train on them.
- Run once: keyword rules, the first model and the new model on the same 150 items, through the app's own sorting code.

## Choosing, on the 400 random labelled items only
Frozen MiniLM vectors with logistic regression, balanced classes, C in {0.3, 1, 3, 10}. Five folds by near-duplicate group: the model
never scores an item it learned from. Options:
- **Sources:** (a) the 600 items alone; (b) with HuffPost and MN-DS; (c) b plus New York Times and Wikipedia; (d) c plus the section labels.
- **Weight of the 600 items** against the others: 1, 5 or 20.

Score: macro-F1 over the answers present. On a tie within 0.005 the option with fewer sources wins, then the smaller weight.
**Confidence limit:** the lowest from 0.30 to 0.90 at which at least 80% of suggested categories are right on the same out-of-fold answers, else
0.90. **Rule for Pakistani words** (hold an INTERNATIONAL answer when the text has a PAKISTAN dictionary word): kept only if it raises the share right
without lowering the number right.

## Rule for replacing the first model
On the 150 items the new model must give more right categories than the first model, with the 95% interval of the difference (2,000 bootstrap
draws of story groups) above 0, and be right in at least 70% of the categories it suggests. Otherwise the first model stays. Ahmed sees the
results before PR 70 changes in any way. An admin still approves every item.

150 items give wide intervals, and a few categories will have only a handful of items. That will be said with the result. NFR-13 stays Blocked.

## Changes after the first commit
Made on 27 Dec 2026, before Ahmed's labels were received:
- **Clarified, keyword rules.** The first model cannot say PAKISTAN, so the app let a PAKISTAN suggestion from the keyword rules stand. The new model can
  say it, so it decides alone. The first model keeps its own rules in the test.
- **Diagnosis added, not used for any choice:** how the score grows with the number of labelled items, and how the first model does on the 400 random
  items, which it had never seen.

**Locked before the test:** option (a), the 600 labelled Pakistani items alone, MiniLM with logistic regression, C 1.0, confidence limit 0.45, no rule for Pakistani
words. Adding any of the public sources lowered the score (best macro-F1 0.641 alone, 0.605 with HuffPost and MN-DS, 0.597 with New York Times and
Wikipedia as well, 0.598 with the section labels too).

| File | SHA-256 |
|---|---|
| new `model.npz` | `0464f7a9a2bf4b3ed74ba2586e235aea0c731c517d59fbe3f374359164d5c584` |
| first `model.npz` | `7d373126f71aba7c319744f3ff0cf50293842c3eabd0579291ed9922ca0872f9` |
| 150 test items, without labels | `19e692d3e89a665d6f5fa50987652da44a354a7cbb3c38a662ba2b832e73dfae` |
