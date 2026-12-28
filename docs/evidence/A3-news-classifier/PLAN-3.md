# Plan 3: more labelled Pakistani headlines and a clearer PAKISTAN rule

Written and committed on 27 Dec 2026, after the result in `README-2.md` and before any new item was read, labelled or trained on. Changes made after
this point are listed at the end with the reason. Ahmed approved the three steps and the rule for PAKISTAN on 27 Dec 2026.

## Why
The second model was right in 40 of 50 suggestions, but in none of the 23 items Ahmed labelled PAKISTAN. Its score was still rising with the number of
labelled items (macro-F1 0.53, 0.60, 0.61 and 0.64 with a quarter, half, three quarters and all of the 600).

## The rule for PAKISTAN
PAKISTAN is security, health, education, minorities and disasters inside Pakistan, when they matter for a province or the whole country. Protests and social
conditions count too. Courts, politics and elections stay GOVERNANCE. The other reading rules in `PLAN-2.md` stay, with one change that follows from the rule: floods and other
disasters that hit people in Pakistan are PAKISTAN; water, wildlife, smog and climate are ENVIRONMENT. Vaccines and medical research stay SCIENCE_TECH.

The first 600 labels are brought into line with this: five items about floods and a deadly gas leak in Pakistan move from ENVIRONMENT to PAKISTAN.
Nothing else in them changes. Ahmed's labels are never changed.

## Training items
1. The 600 items, with those five changes.
2. **The 150 items Ahmed labelled.** They are used up as a test. He labelled them with an earlier version of the rules, so a few may differ from the new rule.
3. **1,200 more items from 2020, labelled by an AI (Claude)** from title and excerpt: 500 at random, and 700 that the second model's top answer calls PAKISTAN (300),
   ENVIRONMENT (200) or SCIENCE_TECH (200). If a group has fewer items, it gives what it has. No person has checked these labels.

The public datasets are not used again: they lowered the score last time.

## Test: 150 new items labelled by Ahmed
Drawn like the first 150: at random, January to March 2021, with an excerpt, no near-duplicate of any training item, of the first 150 or of another test
item. Ahmed labels them without seeing any model answer, and the model is locked before his labels are opened. The person writing this plan does not
read them before the test. Run once: keyword rules, first, second and third model on the same items.

## Choosing
As in `PLAN-2.md`: frozen MiniLM, logistic regression, balanced classes, five folds by story group, C in {0.3, 1, 3, 10}. Weight of Ahmed's items against the others: 1, 3 or 5.
Scored on the random items only (400 + 500 + Ahmed's 150). Best macro-F1; a tie within 0.005 keeps the smaller weight and then the smaller C.
**Confidence limit:** the lowest from 0.20 to 0.90 in steps of 0.05 at which at least 80% of suggested categories are right on those out-of-fold answers, else 0.90.

## Rule for replacing the second model
On the new 150 items the third model must give more right categories than the second, with the 95% interval of the difference above 0, and be right in at least 70% of
the categories it suggests. Otherwise the second model stays. PR 70 changes only when Ahmed says so.

## Locked before the test (27 Dec 2026, before Ahmed's new labels were received)
1,800 AI-labelled and 150 person-labelled items, 1,950 in all. MiniLM with logistic regression, C 3.0, Ahmed's items at weight 1, confidence limit 0.50. Out-of-fold on the
1,050 random items: macro-F1 0.717, 475 right of 585 suggested categories (81%); PAKISTAN 65 right of 85. Those items also chose the settings and 900 of
their labels are an AI's, so this is not a test result. Details: `training-3.json`.

| File | SHA-256 |
|---|---|
| third `model.npz` | `410ff5f34a3587b84d42192946984ba8ff59258ed0d3429d521bd4f8186ff5db` |
| second `model.npz` | `0464f7a9a2bf4b3ed74ba2586e235aea0c731c517d59fbe3f374359164d5c584` |
| first `model.npz` | `7d373126f71aba7c319744f3ff0cf50293842c3eabd0579291ed9922ca0872f9` |
| 150 new test items, without labels | `bfcb16d6fd4e1b12c33a4b1a951382d5f018e774b29a79cee62affe44e810c8b` |
