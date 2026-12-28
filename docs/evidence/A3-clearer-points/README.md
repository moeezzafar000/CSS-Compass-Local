# Clearer points and known wrong facts for the six written questions

27 Dec 2026, branch `feat/M05-clearer-points`, from `develop` at 185c812. Requirements FR-026 and FR-028. Decision D37.

**These are small checks on answers written by AI or by the team. They are not student answers and not accuracy.**

## 1. Full-sentence points: tried, not used
`docs/modules/M05.md` advised writing each expected point as full sentences. Drafts were written for all 24 points
(`points-tried.json`) and compared with today's short ones, with the real MiniLM model and the app's 0.60 threshold.

| Check | Short points (today) | Full sentences |
|---|---:|---:|
| The six model answers: points detected, of 24 | 8 | 16 |
| Six new partial answers: points they cover, shown as detected, of 12 | 2 | 8 |
| Six new partial answers: points they **do not** cover, shown as detected, of 12 | 1 | **5** |

The sentences give more right ticks and also more wrong ones. A wrong tick tells a student that a missing point is
there, so the drafts were left out. They were revised twice on the model answers and the two demo answers. The partial
answers (`partial-answers.json`) were written before the last revision, were not used for it, and were scored once.

It also turned out that full-sentence aliases break the keyword-stuffing check: it counts every alias word as a keyword,
so it refused 4 of the 6 model answers. For the table, that
check was changed to ignore long aliases; the change was then undone. Aliases should stay short unless that check changes.

## 2. Known wrong facts: added
28 short phrases for common mistakes, such as "presented by the Congress" or "passed in 1930" for the Lahore Resolution.
They use the caution rules the app already has. When one is in the matched passage, the point becomes "uncertain" and
the student is told to check it against the notes.

- Nine sentences with a listed mistake: 5 were shown as "detected" before, none after. The same author wrote the sentences
  and the phrases, so this shows that the rules work, not how often they will help.
- 23 other answers (model, demo, partial and test answers): no result changed.
- **Only the listed wording is caught.** A mistake phrased another way can still be shown as "detected".

## Checks
`cd backend && uv run pytest tests/unit/test_rubric_wrong_facts.py`, and with the model installed
`tests/test_semantic_minilm.py`.
