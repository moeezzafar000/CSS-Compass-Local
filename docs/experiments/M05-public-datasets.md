# M05 test on public, already marked student answers: plan

Written on 27 Dec 2026, before any score was computed on any of this data. The commit that adds this file comes before the
commits that add the scripts, the settings lock and the results. Results: `docs/evidence/A3-public-answers/`.

## What this can and cannot show

There are no CSS answers with human marks yet, so this tests M05's matching method on public data instead.

- The answers are about **school science** and **university computer science**, in short answers. They are not CSS answers,
  so **no result here is CSS accuracy**.
- The app checks several separate key points in one long answer. These datasets give **one label or mark for the whole
  answer**. Each question's reference answer is therefore treated as one key point.
- NFR-12 stays Blocked. Its gate needs 72 or more held-out CSS answers. The numeric index stays off and the app's thresholds
  stay 0.35 / 0.60, whatever the result.

## Data

| | SciEntsBank | Mohler (UNT short answers, version 2.0) |
|---|---|---|
| Content | School science, 15 domains | Introductory data structures course, University of North Texas |
| Used here | 196 questions (one reference answer each), 10,804 answers | 81 open-ended questions, 2,273 answers. The 6 selection or ordering questions are left out, as the authors do |
| Marking | One of five labels per answer. The task paper says question-specific heuristics gave a first label and people then revised it by hand | Two people marked every answer: the course teaching assistant and one of the authors. Their average is the reference |
| Copy used | `nkazi/SciEntsBank` on Hugging Face, revision `abaadf77` | `nkazi/MohlerASAG` on Hugging Face, revision `dac06732` (`Viswa45/ASAG` is a copy of it with the same data card) |
| Licence | The data card says CC BY 4.0. The 2013 task page offered the data for download, and I found no licence text there | The data card says CC BY 4.0. The author's own download page says its data and software are under the GNU GPL |
| Paper | Dzikovska et al. 2013, SemEval-2013 Task 7, https://aclanthology.org/S13-2045 (answers from Nielsen et al. 2008) | Mohler, Bunescu and Mihalcea 2011, https://aclanthology.org/P11-1076 |

Both licences allow this use with credit. Neither dataset is copied into Git. The scripts read a local copy and check its
SHA-256.

## Methods compared

Both run through the app's own evaluator, `semantic_evaluation.evaluate_answer`, as in `M05-comparison.md`. Sentences,
windows, the target text and the negation guard are the same. Only the vectors differ.

1. **MiniLM**: the app's frozen `all-MiniLM-L6-v2`. Nothing is trained.
2. **TF-IDF**: `scripts/m05_compare/tfidf.py`, fitted on development answers and all reference answers. Reference answers are
   known inputs, as in the existing tool. No test answer and no test label is used to fit it.
3. **Always "detected"**: a trivial check, because many answers in both datasets are correct.

One rubric per question, with one concept whose description is the reference answer and which has no other aliases. The question
text is not used. The subject code `PA` is passed only because the evaluator refuses other subjects.

The app's input checks (keyword list, repetition, stuffing) were written for long answers. The main test switches them off, so
it measures matching. A second view applies them, and an answer they refuse then counts as not detected.

## From marks to the app's three results

| Reference value | SciEntsBank | Mohler (average of the two marks, 0 to 5) |
|---|---|---|
| 2, point expressed | correct | 4 or more |
| 1, partial | partially correct or incomplete | 2 or more, below 4 |
| 0, missing or wrong | contradictory, irrelevant, non-domain | below 2 |

A positive is value 2. A prediction is positive only when the app would say "detected". "Uncertain" counts as not detected.
This is the rule of protocol D24.1.

## Split

- **SciEntsBank:** the official split. Development is `train` (4,969). The main test is unseen questions plus unseen domains
  (`test_uq` and `test_ud`, 5,295 answers), because the app will meet questions it was not tuned on. `test_ua` (540, new answers
  to development questions) is reported separately.
- **Mohler:** there is no official split. Whole assignments go to one side: odd exercise numbers (E01, E03 ... E11) are
  development, even ones (E02, E04 ... E12) are test. The same students probably answered on both sides. The data has no student
  ids, so this cannot be checked. Two questions ("what is a pointer", "what is a queue") appear in more than one exercise. Any
  test question whose text also appears in development is removed from the test and counted.

## Settings

Tuned on development answers only, separately for each dataset, with the project's rule (`metrics.tune`): among threshold pairs
with precision of at least 0.80, take the highest F1. If no pair qualifies, take the highest F1 and mark it "not qualified".

- **Main grids:** those of SRS 6.8 (MiniLM low 0.35/0.45/0.55, high 0.60/0.70/0.80; TF-IDF 0.05 to 0.95 in steps of 0.05).
- **Equal grids:** the TF-IDF grid for both methods, because the main grids give TF-IDF many more choices.
- **The app's current setting** (0.35 / 0.60) for MiniLM, with no tuning.

## Measures

- **Main:** F1 of "detected" on the main test at the main-grid settings, and the difference MiniLM minus TF-IDF.
- Precision, recall, the 3 by 3 table, quadratic weighted kappa, and counts.
- **AUC:** the chance that a random positive answer scores higher than a random other answer. It needs no threshold, so it shows
  whether the similarity itself is useful.
- Mohler only: Spearman correlation of the similarity with the average mark. The two markers are also compared with each other
  in the same way (value 2 or not, F1, kappa, Spearman), to show how far people agree.
- Each view again with the input checks on, and with the negation guard off.

**Uncertainty:** 95% percentile intervals from 2,000 bootstrap draws of whole questions (seed 2027), with the same draws for both
methods. "Better" is claimed only when the interval of the difference does not include 0.

Not measured: the index, eligibility and coverage error. With one key point per question they mean nothing.

## Rules for the test part

1. The development run writes a lock with the settings and hashes of the data and scripts. The lock is committed first.
2. The test run refuses to start if a script or data file changed since the lock, or if a result file already exists.
3. It runs once. Every measure listed here is reported, including any where MiniLM is no better than TF-IDF.
4. After the test, error examples are read and described in our own words. Nothing is tuned again.

**Already seen before this plan:** the data cards, which print how many answers of each label each SciEntsBank split has, and the
2011 paper's average marks (4.43 and 3.94). No similarity score had been computed on either dataset.

## Amendment 1, 27 Dec 2026, after the development run and before any test run

The development run showed a problem with the main measure on SciEntsBank. The rule asks for precision of at least 0.80. TF-IDF
can reach that only by accepting almost nothing (recall 0.02). MiniLM cannot reach it on its main grid, so it falls back to its
highest F1. The two methods are then set up for different goals, and the F1 difference mostly shows that.

- The planned main measure stays and is reported, with this warning.
- One view is added: **best F1**. Both methods use the equal grid and take the highest development F1 with no precision
  condition. The tie-breaks do not change.
- To judge which method is better, read AUC (already planned) and best F1 together with the main measure.

Nothing else changes. The settings from the first development run must come out the same in the second one.
