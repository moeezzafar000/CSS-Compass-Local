# A3 evidence: demo rehearsal (Plan 1, step A3)

A technical rehearsal run by an AI (Claude) driving real Google Chrome 159 with Playwright, on 27 Dec 2026. **It is not
a trial by students or by Ahmed**, and it says nothing about how accurate the feedback is.

Version rehearsed: `develop` at `9b46c41` (PR 66, the slow-marking fix, is merged and included). The only change on top
is the one-command launcher `backend/scripts/demo.sh` and these docs (branch `docs/A3-demo-rehearsal`).
Machine: Apple M1, 8 GB, macOS 26.6.2, MongoDB 6.0.4, Chrome 159. Real MiniLM (`all-MiniLM-L6-v2`) switched on
(`SEMANTIC_MODEL_ENABLED=true`), `uv sync --group semantic`. Content: the placeholder set only (`data/fixtures`).
No dataset, answer or label from `chatgpt-handoff/` was opened or used; the two typed answers were written for the demo.

## Isolation

Every run used the guarded `scripts.demo_reset` on a throwaway database **`css_compass_a3_demo`** with demo-only
`FILE_STORAGE_DIR` and `DELETION_LEDGER_COPY` under `backend/storage/a3-demo/` (ignored by Git). `css_compass`, the
default storage paths and every other database on the Mac were never read or changed. An older database
`css_compass_demo` (5 Dec, accounts at `example.com`) was left alone: the reset guard would have refused it. Run
folders below each started from a clean reset (the script resets, then starts the API, the worker and the site).

## Files

| File | What it is |
|------|------------|
| `rehearsal.mjs` | The driver (13 steps). Needs `playwright-core` installed in the folder you run it from; see the header. |
| `run1/`, `run2/` | `summary.json` (times, what the page said, browser and server problems) and the screenshots (1366 px wide). |

## Result: both runs passed 13 of 13 steps

| Step | Run 1 (s) | Run 2 (s) |
|------|-----------|-----------|
| 01 sign in | 2.5 | 2.4 |
| 02 start a Pakistan Affairs / Freedom movement practice set | 2.8 | 2.5 |
| 03 answer four questions (MCQ, MCQ, short, written) | 6.7 | 6.7 |
| 04 submit and wait for the result | 5.4 (submit to result **4.1**) | 5.5 (submit to result **4.2**) |
| 05 read the written-answer feedback | 1.5 | 1.5 |
| 06 progress and study-next | 2.9 | 2.9 |
| 07 library, open and save a note, bookmarks | 5.9 | 6.0 |
| 08 practise again | 9.1 | 9.2 |
| 09 submit second attempt and read feedback | 5.5 (submit to result **4.1**) | 5.5 (submit to result **4.1**) |
| 10 progress after two attempts | 1.5 | 1.5 |
| 11 assistant, question the notes cover | 11.2 (answer **8.9**, first use of the model) | 10.9 (answer **9.1**) |
| 12 assistant, question the notes do not cover | 1.7 | 1.7 |
| 13 sign out | 0.9 | 0.8 |

Machine time for the whole script was about 70 s each run (the times include the driver's own waits for autosave).

What the real model did, identical in both runs (the model was never forced):

- Attempt 1, thin answer: **2 detected, 0 uncertain, 2 not detected** (demand for separate states; 1940 Lahore session
  detected). The multiple-choice answers were 1/1 each; the short answer was marked; no total (a written answer has no mark).
- Attempt 2, fuller answer: **2 detected, 2 uncertain, 0 not detected**. The two missing points moved from not
  detected to uncertain, not to detected.
- Progress after two attempts: "Pakistan Affairs: 4 of 12 questions attempted", objective marks 100% from 6 answers,
  AI coverage index "No data yet".
- Assistant: the covered question returned the one placeholder passage with its source and "Match 0.53"; "What was the
  GDP of Brazil in 2019?" returned "Insufficient evidence".

Browser and server problems: none except one `401 GET /api/v1/me` on the sign-in page before login (expected; the site
asks who is signed in). API log: 0 errors, 0 server (5xx) answers. Worker log: 0 errors; one Hugging Face warning about
unauthenticated downloads.

## Faults and limits found (none breaks the demo, so no fix PR was made)

1. **A plain `uv sync` removes the model.** I did it by mistake: with the `semantic` group missing the worker logs
   "sentence-transformers is not installed" and the result page stays on "waiting to be marked" (still 61 s later).
   `demo.sh` now runs `uv sync --group semantic` first. A student would see an endless wait rather than a clear error.
2. **Study next ignores the written gap** (rule M04-R1, by design): after all multiple-choice answers were right it
   moved to another topic. The plan's "review this concept" link from M05 to M04 is Plan 2, not built.
3. **Content is placeholder**: a note is one sentence ("Placeholder text for development..."), so the note page and the
   assistant passage show that sentence. Needs Ahmed's content approval.
4. **Lecture links cannot play** (not YouTube links); the page says so.
5. **Raw "Subject ID" text box** on Progress and Study next filters. (Plan 2 lists subjects by name.)
6. **The first assistant question after start takes about 9 s** (the model loads in the API); later ones 0.5 to 1.6 s.
7. **Concept result for the fuller answer is "uncertain", not "detected"** for two points. That is the provisional
   configuration, not a defect, but a viewer may ask. There is no accuracy result to point to.
8. `demo.sh` is bash for macOS. Windows has the manual steps in `docs/runbooks/demo-setup.md`.
9. Not rehearsed: admin screens, mock paper, current affairs, trends, a phone-sized screen, MongoDB 8.0, Windows, a
   second machine, a recorded backup video.

The Phase 1 rule "the worked journey runs twice with **reviewed** content" is **not met**: it ran twice, with
placeholder content.
