# A1.21 evidence: speed, keyboard, contrast, layout and log privacy checks

Branch `chore/repo-nfr-checks`, from `feat/M07-news-duplicates` (A1.20, PR 64; the stack 51 to 64 is not merged).
Requirements: NFR-01, NFR-02, NFR-03, NFR-06, NFR-07, NFR-14. Decision D30. Method: `docs/experiments/NFR-checks.md`.

Every number below was measured on 27 Dec 2026 on the machine described. Nothing here was measured on MongoDB 8.0,
on Windows, on a phone or tablet, on a separate server, or with real users or real content.

## Machine and data

- Apple M1 (8 cores), 8 GB RAM, macOS 26.6.2, Python 3.12.16, MongoDB 6.0.4 (Homebrew), one uvicorn process, one
  worker. API, worker, MongoDB and the 10 load clients all ran on this one laptop, so clients and server shared CPU.
- Load average (1, 5, 15 min) at the start of run 4: 5.26 4.71 5.48; at the end: 4.81 4.65 5.43. macOS background
  services (mostly `mobileassetd`) were busy throughout; I did not stop them. The numbers are for a busy laptop.
- Data (scratch database `css_compass_nfr_scratch`, dropped after the run): 317 published resources (the placeholder
  fixtures plus 300 generated "[Synthetic load]" notes of 150 to 450 words), 827 search chunks, 88 published
  questions (30 of them generated GSA MCQs), 6 subjects, 15 users (10 load students). All synthetic.

## Timed run (NFR-01, NFR-02, NFR-03)

Command: `MONGODB_URI=mongodb://localhost:27017/css_compass_nfr_scratch uv run --group semantic python -m
scripts.nfr_checks.run --out <new folder>`. Full output: `run4-results.json` (this folder). Seconds, nearest-rank
percentiles.

| Check | n | p50 | p90 | p95 | max | SRS target | On this machine |
|---|---|---|---|---|---|---|---|
| NFR-01 list and search, all | 500 | 0.015 | 0.019 | 0.021 | 0.093 | p95 ≤ 2 s | Met |
| NFR-01 list only | 250 | 0.015 | 0.018 | 0.020 | 0.092 | | |
| NFR-01 search only | 250 | 0.016 | 0.020 | 0.024 | 0.093 | | |
| NFR-02 submit acknowledgement (30 MCQs) | 50 | 0.011 | 0.059 | 0.062 | 0.063 | | |
| NFR-02 submit to COMPLETED result | 50 | 1.522 | 1.628 | 1.717 | 1.729 | p95 ≤ 3 s | Met |
| NFR-02 queue wait (stored times) | 50 | 1.432 | 1.515 | 1.624 | 1.631 | | |
| NFR-02 marking compute (stored times) | 50 | 0.000 | 0.001 | 0.001 | 0.001 | | |
| NFR-03 written submit acknowledgement | 50 | 0.010 | 0.013 | 0.013 | 0.014 | p95 ≤ 2 s | Met |
| NFR-03 feedback compute, one worker | 50 | 0.287 | 0.310 | 0.318 | 0.352 | p90 ≤ 30 s | Met |
| NFR-03 queue wait (reported separately) | 50 | 10.441 | 17.774 | 18.492 | 19.001 | none set | |

- NFR-01: 10 concurrent clients, 250 list and 250 search requests on `GET /materials`, 0 failures.
- NFR-02: 10 clients, 5 attempts each, 30 MCQs per attempt; all 50 attempts COMPLETED with 1,500 items MARKED. Most of
  the time to a result is the worker's 2 s poll (queue wait); marking itself took under the 1 ms resolution of the
  stored times. This run did not re-check each mark against the keys; exact grading is covered by the existing tests.
- NFR-03: answers of 154 to 590 words (p50 381), plain synthetic sentences. All 50 went through the full model path
  (`FEEDBACK_READY`; attempt status `COMPLETED_PARTIAL` because written answers carry no mark in the pilot). The 50
  were submitted in a burst by 10 clients, so they queued behind each other at one worker: that is the queue wait.
  Compute is marking start to commit (spaCy, MiniLM, matching, storing), from the stored times.

### Earlier runs, kept for honesty

- Runs 1 and 2 stopped with 422: the placeholder DESCRIPTIVE questions accept 400 words and the tool sent up to 590.
  The tool now raises the limit to 600 in its own copy of the fixtures (never in `data/fixtures`). No numbers used.
- Run 3 finished but is **not used** for NFR-03: its filler answers had no verbs, so every one was "unsupported input"
  (`GUIDANCE_ONLY`) and the model never ran. The generator now writes prose that passes the input checks (tested in
  `tests/test_nfr_checks.py`). Run 3 also started timing while the worker was still building search data, which
  showed a real fault (below): MCQ submit to result p95 was 8.938 s there.

## Faults found and fixed (small, with tests)

| Fault | Fix | Test |
|---|---|---|
| The submit dialog did not keep focus: Tab moved to "Exit" and the page behind the overlay; Escape did nothing; closing left focus on the page body. Seen in the browser by keyboard. | `practice/Dialog.tsx` traps Tab and Shift+Tab, Escape cancels, focus returns to the control that opened it. Checked again in the browser: three Tabs stayed in the dialog, Escape closed it and focus went back to "Review and submit". | `practice/Dialog.test.tsx` (3 tests) |
| No way to skip the header: 14 Tab stops before the library search box. | `components/layout/SkipLink.tsx`, first in the student and admin layouts; `<main>` takes focus. | `components/layout/SkipLink.test.tsx` |
| The brass "404" and the landing page step numbers were 2.81:1 on the light canvas (large text needs 3:1). Measured by `ui-checks.js` on the 404 page at all three widths. | New token `--accent-text` (#826a38, 4.57:1 on the canvas; dark theme unchanged) used by `text-brass-text`. The decorative brass stays for rules and borders. | `src/designTokens.test.ts`: every text token is at least 4.5:1 on the canvas and on a surface in both themes, status text on its own surface, button text on the action colour (22 tests) |

## Keyboard (NFR-07, first part)

In the in-app browser at 1366 × 900, dark theme, no mouse: sign in; library search (`essay`, 2 results); start a
practice set (arrow keys and Space for the choices); type a short answer and pick an MCQ option with Space; Review
and submit; the result page (5 / 17) after the worker marked it. The focus ring was visible on every stop (2 px
outline, `--focus-ring`). Not checked by keyboard: admin screens, the assistant, account deletion, past papers.

## Contrast and layout (NFR-06, NFR-07)

`docs/experiments/ui-checks.js` ran on 34 screens at 360, 768 and 1366 px in the light and the dark theme (204
screen checks, 8,472 text elements measured): 18 student screens (home, library, search, subject, past papers,
books, bookmarks, a note, practice, attempts, a result, progress, recommendations, current affairs, lectures, trends,
assistant, account), 11 admin screens (lists and new forms for materials, questions, rubrics; generator; current
affairs; analytics; users), the 404 page signed in, and the signed-out home, sign in, register and 404 pages. Data was the placeholder seed
(`css_compass_ui_demo`, dropped afterwards).

- After the brass fix: 0 pages with sideways scrolling, 0 clipped or off-screen controls, 0 text under the WCAG
  ratio, 0 text with an unknown background.
- The checker sees each screen as it loads: no hover or focus states, open menus, dialogs, validation errors, long
  real content or zoom. It does not judge reading order or screen-reader names. Widths were set in an iframe in a
  desktop browser, not on a phone.

## Log privacy (NFR-14)

- Run 4 seeded 45 private values (12 passwords, 10 emails, 11 session tokens, 10 CSRF tokens, 2 answer texts) and
  searched `api.log` (2,884 lines) and `worker.log` (18 lines) for each, plain and URL-encoded: **0 found**.
- `tests/test_log_privacy.py` (new) repeats this inside the test suite at INFO level, including a forced server
  error, a forged token and logout: 0 found.
- The UI session's API log (546 lines) held neither the session's test password nor any account email.

## Larger faults listed, not fixed

1. **Search indexing blocks marking.** The worker builds search data inside the same loop as marking. In run 3, the
   first 10 MCQ attempts arrived while it was indexing 311 resources (about 16 s) and waited up to 8.75 s; MCQ submit
   to result p95 was 8.94 s, over the 3 s target. It will recur whenever many resources are published at once.
   A fix (index in its own thread or process, or cap the indexing per cycle) changes the worker design, so I left it.
2. **One worker for written feedback.** 50 answers sent at once waited up to 19.0 s in the queue. The SRS sets no
   queue-wait target; the compute per answer was well inside 30 s.
3. **DEBUG logging exposes private data.** PyMongo's command logging at DEBUG prints whole documents (emails,
   password hashes, session token hashes, answers). Routine logs are INFO, so NFR-14 holds, but DEBUG must never be
   switched on in a shared deployment. Unhandled errors and failed marking log a traceback; an exception message that
   quoted an answer would reach the log. No such message exists today.
4. **Focus after moving between questions and pages.** After "Next question" focus stays on the button, not on the new
   question; after a route change focus returns to the top of the document. Both work by keyboard but cost extra
   Tabs and do not announce the new content to a screen reader.
5. **Not measured.** The five-user walkthrough (needs participants and consent), real phones and tablets, a screen
   reader, MongoDB 8.0, Windows, a separate server, and load above 10 clients.
