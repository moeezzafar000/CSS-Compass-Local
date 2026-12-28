# M06 similar past-paper questions and suggested topics: plan and result (D43)

The sections up to "Decision rule" were committed (e96f4ee, which became 184a74a when the branch was rebased) before any method was written or run; "Result" was added after.

Ask (Ahmed, 27 Dec 2026, item 4): group similar past-paper questions and suggest their topics
with AI, for an admin to approve, compared with a simple baseline. If the AI does not beat the
baseline, it stays out of the app and the result is reported.

## Data

- **Questions:** the 131 question summaries in the 19 approved past papers (15 FPSC-confirmed,
  4 third-party copies, labelled as such), 68 Current Affairs (CA, 11 papers) and 63 Pakistan
  Affairs (PA, 8 papers). They are the "**Question N** (M marks): text" lines of each paper's
  body. The summaries were written for the project by an AI and no person has reviewed them;
  the papers carry paper-level topic tags from the same batch. The combined file is not in Git;
  its SHA-256 is `e4aab5325a8531b2d73674beef3adf97f1f9cd33b60dc87a6457627fb456da14`.
- **Labels: written by an AI (Claude) on 28 Dec 2026**, before any method was written or run.
  No person wrote or reviewed them (`labels_source.py`, the same content as the two files):
  - `topic_labels.csv` (SHA-256 `68c91d43...cb38`): for each question, the acceptable topics of
    its subject, best fit first (one or two).
  - `groups.csv` (SHA-256 `3130160e...0ddd`): 30 groups of 2 to 6 questions that ask about the same
    recurring theme across years (for example CPEC, Kashmir, the 1937 Congress ministries); the
    other 43 questions stand alone (corrected after the run: the plan first said 50; the file was not changed).
- **Split:** CA is the tuning subject and PA the test subject. Nothing is tuned on PA.

## Methods

Both methods see the same text and the same choices; only the representation differs.

| | AI (`minilm`) | Baseline (`tfidf`) |
|---|---|---|
| Vectors | the app's frozen `all-MiniLM-L6-v2` (normalised) | scikit-learn TF-IDF: lower case, English stop words, words and word pairs, sublinear tf, fitted on the subject's questions and topic profiles |
| Topic suggestion | the topic whose profile is most similar (cosine) | same |
| Topic profile, chosen on CA | `name` (the topic's name) or `name+notes` (name plus the titles of its approved notes) | same choice, made separately |
| Grouping | average-linkage clustering of one subject's questions, merging while the average cosine between two groups is at least t; t chosen on CA from 0.30 to 0.90 in 0.05 steps | same, t from 0.05 to 0.80 in 0.05 steps |

Ties on CA: higher score, then higher precision (grouping), then the simpler profile or the higher t.

## Measures

- **Topic agreement:** share of questions whose suggested topic is one of the acceptable labels.
  Also reported: strict agreement (the first label) and the share inside the paper's own batch tags.
- **Grouping:** pairwise precision, recall and F1 over all same-subject question pairs (a pair is
  positive when both questions are in one labelled group).

## Decision rule (fixed now)

Each feature is judged on PA, once:

- **Topic suggestions** enter the app only if AI agreement is at least 0.05 higher than the
  baseline's **and** at least 0.60.
- **Grouping** enters the app only if AI pairwise F1 is at least 0.05 higher than the baseline's
  **and** AI pairwise precision is at least 0.50.

A feature that fails stays out of the app and its result is reported. Results are agreement with
AI labels on AI-written summaries, never accuracy.

## Result (28 Dec 2026, run once)

`python -m scripts.m06_groups.run` at commit e14a0b0 (code; 0289416 after the rebase) on the locked files; real
`all-MiniLM-L6-v2`. Output: `docs/evidence/M06-groups/run_manifest.json`, `run_topic_detail.csv`,
`run_group_detail.csv`. Agreement with AI labels on AI-written summaries, not accuracy.

**Choices made on CA (68 questions):** MiniLM kept the topic names alone (agreement 0.63 against
0.49 with note titles) and grouping at 0.60 (pairwise F1 0.40). TF-IDF took names plus note titles
(0.43 against 0.35) and grouping at 0.10 (F1 0.28).

**Test on PA (63 questions, 46 labelled pairs):**

| | MiniLM | TF-IDF | Difference | Rule | Enters the app? |
|---|---|---|---|---|---|
| Topic agreement (one of the acceptable labels) | 0.56 (35/63) | 0.46 (29/63) | +0.10 | gain ≥ 0.05 **and** ≥ 0.60 | **No**: below 0.60 |
| Strict topic agreement (best-fit label) | 0.40 | 0.33 | | reported only | |
| Suggested topic inside the paper's batch tags | 0.78 | 0.63 | | reported only | |
| Grouping pairwise precision | 0.63 (10/16) | 0.73 (8/11) | | ≥ 0.50 | |
| Grouping pairwise recall | 0.22 (10/46) | 0.17 (8/46) | | reported only | |
| Grouping pairwise F1 | 0.32 | 0.28 | +0.04 | gain ≥ 0.05 | **No**: gain too small |

**Neither feature passed, so nothing was added to the app.** Admins keep tagging topics by hand
(FR-032 says the tags are administrator-reviewed), and no grouping screen exists.

What the output shows:

- MiniLM never suggested PA-01 (Freedom movement) for any PA question: the name alone does not
  resemble "the Lahore Resolution" or "1937 elections". The six questions labelled Freedom movement
  first went to PA-02 (five) or PA-03 (one); four of them count as misses.
- The groups MiniLM found are mostly right but few: it found 10 groups of two or three, such as
  the 1937 Congress ministries (2016, 2019), Kashmir (2016, 2021, 2025) and federalism (2018,
  2024), and missed most of the energy, CPEC and US-relations recurrences.
- The test subject was used once. Changing a profile, threshold or rule now would need new
  labelled questions to test on.
