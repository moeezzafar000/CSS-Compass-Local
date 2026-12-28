# M05 matching on public marked answers: results

27 Dec 2026, branch `feat/M05-public-datasets`, from `develop` at f16c1bb. Requirement: NFR-12, which stays **Blocked**.
Decision D34. The plan, data sources, licences and rules are in `docs/experiments/M05-public-datasets.md`.

**These are school science and computer science answers. This is not CSS accuracy.** Each answer has one label or mark for the
whole answer, so each reference answer was treated as one key point. The app checks several key points in a long answer. No
threshold or index in the app was changed.

## Main finding

**MiniLM was no better than simple word overlap (TF-IDF) at telling correct answers from the others.** Both do better than
guessing, and neither is reliable enough to give marks.

![AUC of both methods on both test sets](chart.png)

| Test part | Answers (questions) | MiniLM AUC | TF-IDF AUC | Difference, 95% interval |
|---|---:|---:|---:|---|
| School science, unseen questions and domains | 5,295 (61) | 0.73 | 0.74 | -0.01 (-0.04 to 0.02) |
| Computer science, unseen assignments | 1,096 (40) | 0.77 | 0.78 | -0.01 (-0.06 to 0.04) |

AUC is the chance that a correct answer scores higher than another answer; 0.50 is guessing. "Correct" means labelled correct
(science) or an average mark of 4 or more out of 5 (computer science).

## When the app says "detected"

MiniLM with the app's current high threshold (0.60), which the tuning also chose on its main grid:

| Test part | Precision | Recall | F1 | F1 if everything is called correct |
|---|---|---|---:|---:|
| School science | 0.60 (0.53 to 0.67) | 0.59 (0.51 to 0.67) | 0.60 | 0.59 |
| Computer science | 0.87 (0.81 to 0.92) | 0.54 (0.46 to 0.63) | 0.67 | 0.84 |

On school science, about 4 in 10 "detected" answers were not fully correct. On computer science the precision looks high, but
73% of those answers are correct to begin with. On development answers, science did not reach the 0.80 precision condition.

## The planned main measure, and why it needs care

F1 of "detected" at the settings chosen on development answers:

| Test part | Setting | MiniLM F1 | TF-IDF F1 | Difference, 95% interval |
|---|---|---:|---:|---|
| School science | Main grid (planned) | 0.60 | 0.29 | +0.31 (0.24 to 0.39) |
| | Equal grid | 0.29 | 0.29 | 0.00 (-0.04 to 0.04) |
| | Best F1 (amendment 1) | 0.62 | 0.65 | -0.03 (-0.050 to -0.004) |
| Computer science | Main grid (planned) | 0.67 | 0.75 | -0.09 (-0.13 to -0.04) |
| | Equal grid | 0.78 | 0.75 | +0.03 (-0.01 to 0.06) |
| | Best F1 (amendment 1) | 0.78 | 0.75 | +0.02 (-0.01 to 0.06) |

**The +0.31 must not be quoted as a win for MiniLM.** The rule asks for 0.80 precision. TF-IDF met it on development answers by
accepting almost nothing. MiniLM could not meet it, so it was set for the highest F1 instead. With the same choices for both, the
gap disappears or slightly favours TF-IDF. This was written down before the test run (amendment 1).

## Other planned results

| | School science | Computer science |
|---|---|---|
| New answers to development questions (540), AUC MiniLM / TF-IDF | 0.71 / 0.70 | not available |
| Unseen questions only (733 answers, 15 questions), AUC | 0.74 / 0.70, difference +0.04 (-0.07 to 0.12) | |
| Unseen domains only (4,562 answers, 46 questions), AUC | 0.73 / 0.74, difference -0.02 (-0.04 to 0.01) | |
| Spearman correlation with the average mark, MiniLM / TF-IDF | | 0.47 / 0.49 |
| Quadratic kappa with the reference at the main settings, MiniLM / TF-IDF | 0.36 / 0.14 | 0.24 / 0.33 |
| Answers the app's own input checks would refuse | 386 of 5,295 | 171 of 1,096 |
| MiniLM F1 with those checks on | 0.58 | 0.59 |
| MiniLM F1 with the negation guard off | 0.62 | 0.75 |

**How far the two people agree** (computer science): Spearman 0.57, and the same "4 or more" decision for 78% of answers. People
do not agree fully either, so no method could match these marks perfectly.

## Error examples (MiniLM, test answers, in our own words)

The answers were read after the test run. Nothing was tuned on them.

| Answer | Score | What happened |
|---|---:|---|
| WA.12b.368.1 | 0.97 | The student says water is denser than corn syrup. The reference says the opposite. Same words, opposite meaning, "detected" |
| WA.12c.600.1 | 0.96 | The same mistake for oil and corn syrup |
| WA.12b.188.1 | 0.97 | The statement matches the reference, but the answer is labelled wrong, probably because the reason given is wrong |
| E04.Q03.A09 | 0.10 | The reference is only two words ("by reference"). The student describes what is passed instead, was given 4 or more, and is "not detected" |
| E12.Q10.A00 | 0.35 | The student gives a formula for the height of a tree. It is marked correct, but the reference has words only |
| E10.Q03.A22 | 0.83 | Almost the reference itself, but it contains "no", so the negation guard holds it as "uncertain" |

Counted after the test, not planned: MiniLM called 147 of the 481 answers labelled *contradictory* "detected" (31%). Negation is not
the cause there. The guard only sees words such as "not", and swapped facts have none.

## What this means for the project

- "Detected" must never be read as "correct". The app's feedback page already explains it as "a passage matches it closely",
  calls the result advisory and shows the passage. The green "Detected" badge could still be misread.
- Keeping the numeric index off is right.
- A reference point phrased in several ways should help short references, but that was not tested here.
- MiniLM may still help where students paraphrase long answers. These short answers do not show it. CSS answers with human marks
  are still needed.

## Limits

- Short answers (usually one sentence), other subjects, and school pupils or first-course students.
- SciEntsBank labels started from question-specific heuristics and were revised by hand. Mohler has two markers, one of them an
  author of the paper.
- The intervals resample whole questions. There are only 40 and 61 of them, and the same students may appear on both sides.
- One run on one Mac. MiniLM revision and package versions are in the lock files.

## Files and checks

- `lock-*.json` (settings, hashes), `dev-*.json`, `test-*.json` (every measure). Order in Git: plan, scripts, lock, results.
- The test part was run once per dataset. The main AUC, precision, recall, F1 and Spearman were recomputed separately with
  scikit-learn and SciPy from the saved scores and match to four decimals.
- Tests: `cd backend && uv run pytest tests/test_m05_public.py` (invented answers, no model needed).
- The datasets and the per-answer scores are not in Git.

## Credit

Dzikovska et al. 2013, SemEval-2013 Task 7, https://aclanthology.org/S13-2045 (SciEntsBank; answers collected by Nielsen et al.
2008). Mohler, Bunescu and Mihalcea 2011, https://aclanthology.org/P11-1076. Hugging Face copies by Nazmul Kazi:
https://huggingface.co/datasets/nkazi/SciEntsBank and https://huggingface.co/datasets/nkazi/MohlerASAG.
