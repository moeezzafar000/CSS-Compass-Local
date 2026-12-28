# News sorting (M07) against AI labels, 100 development items

27 Dec 2026, branch `feat/M07-news-label-agreement`, from `develop` at f16c1bb. Requirements: FR-038, FR-039 (no change to
either). NFR-13 stays Blocked: it asks for a later held-out set, and this is neither held out nor labelled by a person.
Decision D33.

**This is agreement with AI labels, not accuracy.** An AI (Claude) made the labels at Ahmed's request, and no person has
checked them. The titles and excerpts are short descriptions of Dawn articles written with AI for the study (8 to 15 words
each, title and excerpt together). They are not Dawn's headlines, so the numbers do not show how the app does on a real feed.

## How it was done

1. All 100 items were labelled from the title and excerpt, with the definitions in the labelling sheet: relevant or not, and
   one of the six categories. Each label has a one-line reason and is marked clear (55) or borderline (45).
2. The labels were locked at 2026-12-27 19:49 PKT (sha256 `29c6e551...728ebb`), before the app's keyword rules were read or run.
   The sheet also shows each article's link, and most links contain words from the real headline. The labels were meant to use
   only the title and excerpt, but the links were visible.
3. How to read the app's output was fixed before the first run (see the tool's docstring). The app has no "not relevant"
   answer: it suggests a category or holds the item for an admin.
4. The app's own `news_categories.score` ran on the same text the import scores. Nothing was tuned.

Labels: 79 relevant (International 36, Governance 17, Pakistan 11, Economy 6, Science and technology 5, Environment 4), 21 not.

## Result

| | Count |
|---|---:|
| Category suggested by the app | 1 of 100 |
| Held for an admin as `WEAK` | 99 of 100 |
| No dictionary word found at all | 60 of 100 |
| Agreement on relevance, counting a held item as "not suggested" | 22 of 100 (kappa 0.01, which is chance level) |
| Same category, among the 79 labelled relevant | 1 of 79 |

The one suggestion (satellite internet licensing, Science and technology) matches the label. The 21 "both not" items are not
real rejections: the app held them like nearly everything else. Agreement per category is 1 of 5 for Science and technology and
0 for every other category. Full tables: `summary.md`.

Diagnosis only, a view the app never shows: if one matched word were enough, the app would call 40 items relevant and agree on
45 of 100 (kappa 0.01). It would name a category for 29 of the 79 relevant items, and 18 of those 29 would match.

## Examples of disagreement

| Item | Label | App | Why |
|---|---|---|---|
| N-080, a rise in petrol and diesel prices | Economy | Held, 0.17 | "petrol", "diesel" and "price" are not in the dictionary |
| N-027, fighting in Kursk | International | Held, 0 | No word for war, and neither Russia nor Ukraine is listed |
| N-091, persistent smog | Environment | Held, 0.33 | "smog" alone gives 2 of the 3 points needed |
| N-064, a campaign against Israel | International | Held, 0.33 | "prime minister" points to Governance |
| N-026, a cricket match | Not relevant | Held, 0.17 | "pakistan" matched; sport is not told apart from affairs |

## What it means

- The rule needs matched words worth 3 points (for example one specific phrase and one broad word). Texts this short rarely
  have that.
- Holding an item is the safe outcome: nothing reaches students until an admin publishes it (FR-039, BR-11).
- Real headlines with longer excerpts could do better or worse. That was not measured.
- The dictionary was not changed. Any change should be checked on items other than these 100.

## Files and checks

- Tool: `backend/scripts/m07_compare/run.py`. It refuses rows that are not DEV, a label file that no longer matches its digest,
  and an existing output folder.
- Tests: `cd backend && uv run pytest tests/test_m07_compare.py` (invented items).
- The items, the labels and `items.csv` are kept outside Git, in the project files. The person's labelling sheet is still
  blank. A 20-item sheet without the AI's labels is ready for Ahmed (random sample, seed 20261227).
- The other 100 items (TEST) were not opened.
