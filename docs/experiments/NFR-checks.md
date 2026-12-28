# NFR checks: speed, keyboard, contrast, layout and log privacy (A1.21)

How to repeat the measurements behind NFR-01, NFR-02, NFR-03, NFR-06, NFR-07 and NFR-14. The results of the
first run are in `docs/evidence/A1.21/README.md`. Report only numbers you measured, with the machine, the data
size and the method, and say what was not measured.

## 1. Timed load run (NFR-01, NFR-02, NFR-03) and log scan (NFR-14)

Run in `backend/`, with nothing else heavy running (note the load average the tool records):

```
MONGODB_URI=mongodb://localhost:27017/css_compass_nfr_scratch \
  uv run --group semantic python -m scripts.nfr_checks.run --out ../nfr-run
```

On Windows PowerShell set `$env:MONGODB_URI` first, then run the same `uv run` line.

What it does (`backend/scripts/nfr_checks/run.py`):

- **Guards.** The database name must end in `_scratch`, MongoDB must be on this machine, the database must be
  empty and the output folder must not exist. The database is dropped at the end unless `--keep`.
- **Data.** A copy of `data/fixtures` (placeholder content) plus 300 generated "[Synthetic load]" notes
  (150 to 450 words) and 30 GSA MCQs, seeded and published with `scripts.seed`. In the copy only, the
  placeholder DESCRIPTIVE questions accept 600 words (the SRS pilot maximum; the repo's fixtures say 400).
  No real content, no participant data, nothing downloaded (`HF_HUB_OFFLINE=1`), no feed (`NEWS_FEED_URL`
  removed).
- **Processes.** The API (uvicorn, one process, port 8765) and one worker (`python -m app.worker`, default
  2.0 s poll, MiniLM and spaCy loaded) run as subprocesses with their logs in the output folder. The run
  waits until the worker logs that search data is built, so indexing does not overlap the timings.
- **Accounts.** 10 students registered through the API (`loadNN.<random>@example.test`, random passwords),
  one signed-in HTTP client each (`httpx`, cookie and CSRF token as the browser sends them).
- **NFR-01.** 500 `GET /materials` requests from 10 concurrent clients: half list, half search (`q` from
  10 terms), random page 1 to 3, half filtered by subject. Timed per request on the client.
- **NFR-02.** 50 submissions of a 30-MCQ attempt, 10 clients, 5 each. Each attempt saves 30 answers, then
  `POST /submit` is timed (the acknowledgement), then `/results` is polled every 0.1 s until COMPLETED.
  "Submit to result" is the acknowledgement plus that wait. Stored times split it into queue wait (marking
  start minus submit) and compute (commit minus marking start).
- **NFR-03.** 50 written answers (150 to 590 words, plain synthetic sentences that pass the M05 input
  checks, so the model path runs), 10 clients, 5 each, on the published DESCRIPTIVE questions with rubrics.
  The acknowledgement is timed on the client; queue wait and compute come from the stored times.
- **NFR-14.** Every private value the run used is remembered: the seed password, the 10 student passwords
  and emails, every session cookie and CSRF token, a unique answer marker and one sentence of a stored
  answer. After the run, three probes send a wrong password, a bad registration and a forged cookie. Then
  `api.log` and `worker.log` are searched for each value, also URL-encoded (`scripts/nfr_checks/logscan.py`).
  `seed.log` is not scanned: the seed command prints the demo password by design (it is not a routine log).

Percentiles are nearest-rank, so each reported value is one real measurement (`scripts/nfr_checks/stats.py`).
`results.json` in the output folder holds every figure; it contains no private values.

Limits: everything (API, worker, MongoDB, load clients) runs on one machine, so the clients compete with the
server for CPU. One API process, no proxy, no TLS. Stored times have 1 ms resolution.

## 2. Automated log privacy test (NFR-14)

`cd backend && uv run pytest tests/test_log_privacy.py` drives register, login, wrong login, CSRF refusals, a
written and an MCQ attempt, marking, results, a forced server error, a forged token and logout through the
app, captures every log record at INFO (the routine level) and fails if a password, email, answer, session
token or CSRF token appears.

## 3. Keyboard, contrast and layout (NFR-06, NFR-07)

- **Keyboard.** In a browser with no mouse use: sign in, search the library, start a practice set, answer an
  MCQ and a written question, review and submit, open the result. Check the focus ring is visible and that
  focus never goes behind a dialog.
- **Contrast and layout.** Open each screen at 360, 768 and 1366 CSS px wide in the light and the dark theme
  and run `docs/experiments/ui-checks.js` in the page (console, or a browser tool). It reports sideways
  scrolling, controls whose text is clipped or which sit outside the viewport, and text under 4.5:1 (3:1 for
  large text). It reads the screen as it is: no hover or focus states, open menus or error states, and it
  does not judge reading order or screen-reader names.
- The five-user walkthrough in NFR-07 needs real participants and consent, so it is not part of this.
