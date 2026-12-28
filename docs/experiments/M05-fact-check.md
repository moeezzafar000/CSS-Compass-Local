# M05: can a ready-made model catch wrong facts?

Written on 27 Dec 2026, before any score from the new model was computed. Ahmed approved the approach
the same day: use a ready-made model with no training, test it quickly first, and connect it to the app
only if it clearly wins.

## The problem
`docs/evidence/A3-public-answers/` showed that MiniLM similarity cannot see swapped facts. An answer
that says the opposite of the expected point can still be shown as "detected".

## The idea
The matching stays as it is. For each point with a related sentence (similarity at or above 0.35), a
second model reads the student's sentence and the expected point, and gives a probability that they
**contradict** each other. At or above a limit `c`, the point is shown as "check this fact" and is not
counted as detected. The checker can only take a "detected" away. It never adds one and gives no mark.

- Model: `cross-encoder/nli-deberta-v3-small`, revision `fa280487`, Apache-2.0, used as published.
- First text: the sentence the app shows as evidence. Second text: the expected point.
- Code under test: `backend/scripts/m05_factcheck/checker.py`. It would move into the app only after a pass.

## Data

| | Quick test | Final test |
|---|---|---|
| Source | `nkazi/SciEntsBank`, `train` part: 4,969 answers, 135 questions | `nkazi/Beetle` revision `9c447c2c`, both test parts: 1,258 answers |
| Topic | School science | Electricity and electronics |
| Used before? | Yes, as development data for the A3 test | Never |

Both data cards say CC BY 4.0. The SciEntsBank test parts and Mohler are not used: their one test is
spent. The Beetle `train` part is not downloaded. Files stay outside Git.

Labels used: `contradictory` (a wrong fact) and `correct`. The other three labels count only as "not
correct" when precision is measured.

## What is measured
"Today" is the app's own setting: detected at 0.60 or more, with its negation guard on. The input checks
are off, as in the A3 test, because they were written for long answers.

1. **Caught:** of the contradictory answers shown as "detected" today, the share the checker flags.
2. **False alarms:** of the correct answers shown as "detected" today, the share the checker flags.
3. **Precision of "detected"** before and after, and recall before and after.

Also reported, but never used to pass: the same two shares over every answer at 0.35 or more; AUC of
the contradiction score; and AUC of the model's "agrees" score beside MiniLM similarity.
95% intervals come from 2,000 draws of whole questions, seed 2027.

## Pass rule
- **Quick test:** try `c` from 0.50 to 0.99 (0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.99). Keep values with
  false alarms of at most 5%, and take the one that catches most. **Pass if it catches at least one in
  three.** Otherwise stop: no final test, and nothing changes in the app.
- **Final test, once, with `c` locked:** pass if it catches at least one in three, false alarms are at
  most 10%, and the 95% interval of the precision gain is above zero.

## Limits known in advance
- These are short science answers, so nothing here is accuracy on CSS answers.
- One label covers a whole answer, and the label says whether it contradicts the reference answer.
- The numeric index stays off and NFR-12 stays Blocked whatever the result.

## Result (added after the quick test, 27 Dec 2026)
**The quick test did not pass**, so the final test was not run and nothing was added to the app. No limit was
changed after seeing the scores. The rule needed at least 33% caught with at most 5% false alarms. The best
allowed setting (0.99) caught 23% with 4.5% false alarms. Results: `docs/evidence/A3-fact-check/README.md`.

One wording change after the run: the checker file was written as `backend/app/ai/fact_checker.py` and moved
to `backend/scripts/m05_factcheck/checker.py`, because the app does not use it. Its code did not change.
