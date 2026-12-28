# CSS Compass AI assessment

## What to show in a viva

1. Open Guided writing and choose a Pakistan Affairs or Current Affairs descriptive question. Submit an original answer with one relevant claim and a reason.
2. Show the estimated mark and select a passage. The highlight comes from character offsets in the submitted answer. Rubric targets and answer keys stay on the server.
3. Use Compare a revision to add a missing idea or correct a claim. The second estimate uses the same frozen rubric. It does not overwrite the saved mark.
4. Compare a past-paper writing task. Where a question lacks a rubric, the system labels a less certain writing estimate. Ask which factual claims still need verification.

## How the system differs from a general chatbot

The worker receives a saved question, response and versioned rubric. spaCy identifies sentences, negation and weak inputs. A frozen all-MiniLM-L6-v2 encoder produces 384-dimensional embeddings for the answer and marking points. Normalized vector dot products measure semantic similarity. The system checks for conflicts and keeps evidence spans. No chat prompt or cloud model decides the grade.

For guided writing, the mark equals the available marks multiplied by the supported rubric weight divided by all rubric weight. Uncertain, contradicted or undetected points earn no credit. With four equally weighted points worth 20 marks, two supported points earn 10. Similarity is not a probability of correctness.

For prompts without marking points, the estimator compares each question part with the most relevant sentence. It combines relevance with distinct supporting statements, reasoning and example cues. It discounts repetition and off-topic material. A single unsupported claim can earn at most 25%. The estimate is capped at 80% because factual support cannot be verified without a reference. These thresholds are engineering choices. A prompt-only score cannot establish mathematical correctness, translation quality or factual accuracy.

The application separates objective results from formative estimates in recommendation evidence. Essays and précis retain writing checks and reviewer assessment. Missing models and unusable rubrics do not produce artificial zeros. Optional review leaves the original mark untouched.

## How to evaluate it

Run the behavioural tests in backend/tests/test_formative_scoring.py and backend/tests/test_semantic_feedback.py. These check weighted scoring, rejected inputs, real model ranking, private evidence and choice totals. They do not measure agreement with a qualified examiner. For that, use independently scored student answers, split by question, and report mean absolute error, agreement and unsupported-answer rates separately for each scoring mode.
