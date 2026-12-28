# Final SRS check, 28 December 2026

Compared with the app on the top branch of the stack (PR 88, `feat/M03-past-paper-practice`) plus the fixes of this
branch. Source of the requirement text: the tracker `docs/CSS-Compass-Tracker.csv` (215 rows quoting the SRS). Nothing
here is a result about accuracy: no real student answers, human marks or subject-expert review exist.

## What "Verified" rests on

A row is Verified only when something that was **run** supports it:

1. **Tests in the repository.** Every FR, NFR and BR row names its test files. A script checked that all of them still
   exist (none missing). The full backend suite and the full frontend suite were run on this branch on 28 Dec 2026, on
   MongoDB 6.0.4 (numbers in `PROGRESS.md`; MongoDB 8.0 and Windows were not run).
2. **A real browser run** (`README.md` here): the whole demo script, tonight's new features and the admin screens.
3. **Earlier measurements** kept in `docs/evidence/` (speed, keyboard, contrast, backup and restore). They were not
   measured again today.

Where a row had only a live script kept outside the repository (BR-03), it is no longer called Verified (below).

## Counts

| Kind | Verified | Partial | Missing | Blocked | Unverified | Rows |
|------|----------|---------|---------|---------|------------|------|
| Functional requirements (FR) | 74 | 2 | 1 | 0 | 0 | 77 |
| Quality requirements (NFR) | 3 | 11 | 0 | 2 | 0 | 16 |
| Business rules (BR) | 11 | 3 | 0 | 0 | 0 | 14 |
| API, tests (API, FT, UT, IT, BRT) | 93 | 9 | 5 | 0 | 1 | 108 |
| **All 215 rows** | **181** | **25** | **6** | **2** | **1** | **215** |

Before this check (the tracker on PR 88): 175 Verified, 28 Partial, 6 Missing, 2 Blocked, 2 Unverified, 2 Failed (both
Failed rows were stale notes, see below).

## Rows I changed, and why

| Row | Was | Now | Evidence |
|-----|-----|-----|----------|
| API-28 upload PDF | Failed | **Verified** | The note said "accepts up to 20 MB". Fixed in A1.7; tests for exactly 10 MiB, one byte over, wrong signature; a PDF uploaded in Chrome today. |
| FT-12 content and upload | Failed | **Verified** | Same cause, plus the missing-source and revision tests. The over-limit case ran in tests, not the browser. |
| FT-19 source and version display | Partial | **Verified** | The only gap was "book author is missing"; A1.15 added author and chapters. |
| BRT-05 mock subtotal | Partial | **Verified** | The gap was "no subtotal with a denominator"; A1.18 built it (`tests/test_mock_subtotals.py`). |
| API-07, API-08 subjects and topics | Partial | **Verified** | The counts stayed behind after publishing. Found again in today's run; fixed (D62) with a test that fails without the fix. |
| BRT-09 order inside retrieved text | Unverified | **Verified** | New test `tests/test_assistant_hostile_text.py`: an order inside a published note is quoted as text; no role, status or audit change. |
| BR-03 owner isolation, reviewer access | Verified | **Partial** | Owner isolation has in-repo tests, but the clause "reviewer access needs a request and is audited" cannot be shown (FR-076 does not exist). The old Verified rested on a script outside the repository. |
| FR-026, NFR-11 model revision | text only | Partial/Verified unchanged | "The model revision is not pinned" is no longer true (D61). NFR-11 stays Partial: no second team machine. |
| BR-01 | text only | Partial | "No author field exists" was stale (A1.15). Still Partial: publishing checks the source exists, not that its permission basis is filled in. |

`PROGRESS.md`: "Left out" no longer says the written past-paper questions are missing (D60 added unmarked writing
practice); the checkpoint, the stack and the evidence list were brought up to date.

## What is still not complete

### What code could still fix (no new permission or data needed)

| Item | Rows | Size |
|------|------|------|
| Refuse to publish a resource whose source has no permission basis | BR-01 | small |
| A live kill test: stop the API or worker mid-run and show no acknowledged save is lost and no duplicate result | NFR-08, FT-04, IT-03 | medium (a script in `scripts/nfr_checks/`) |
| A 30-question key fixture run in a browser and a clock-shift run in a real browser | FT-04, FT-17 | medium |
| An interrupted upload test | IT-02 | small |
| The 429 "too many sync requests" answer on the news import route | API-33 | small |
| Marks above a rubric's maximum cannot be entered at all; a rejection test needs a place to enter them | UT-03 | small |
| The 20 fixed student histories for the recommendation rule | FT-07 | medium |
| A UI test with the numeric gate switched on | FT-24 | small (the gate stays off) |
| Model and feed timeout tests against slow stand-ins | NFR-10 | small |
| A restart round trip of the API and worker (not the database) | FT-14 | small; do the database restart only when nothing else uses MongoDB |
| A daily backup schedule on the demo Mac (the tool exists) | NFR-09, BR-13 | small, but it is setup on Ahmed's machine |
| Tag-only past-paper records and a source file hash | FR-031, FR-032 (SP-01) | needs Ahmed's decision first |

### What needs people, permission or real data

| Item | Rows | What it needs |
|------|------|---------------|
| Reviewer marking of essays, précis and held short answers (review requests, marks, audit) | FR-076, FR-051, BR-03, API-19, 36, 37, 50, FT-21, IT-04 | The supervisor's approval (ACT-01), then it is code |
| A permitted real news feed | FR-036, NFR-10 | Documented permission (ACT-05) |
| The accuracy gates for the semantic index and the news filter | NFR-12, NFR-13, FT-24 | Consented real answers with two human markers, and a human-labelled later news set |
| The classifier's training headlines (public release) | FR-038, FR-039 | A decision on the dataset's permission |
| Subject-expert review of notes, MCQs, rubrics, the 19 paper summaries and the 131 writing questions | BR-01, FR-055 | Experts; today everything is an AI draft approved as a batch |
| Approval of the 131 writing-practice questions | FR-031 | Ahmed |
| The five-user walkthrough, a screen reader, real phones and tablets | NFR-06, NFR-07, NFR-15 | Participants and devices |
| Speed and setup on a second machine, MongoDB 8.0, Windows, a separate server | NFR-01, 02, 03, 11, FT-14 | Another machine |
| HTTPS | NFR-16 | A deployment host |
| Off-host backup copy | NFR-09, BR-13 | Somewhere to copy to |

## What I could not check

- Whether any answer the app gives is *right*: no human marks exist. Everything about feedback is "labelled and
  withheld", not "accurate".
- Anything on a phone, in another browser, on MongoDB 8.0, on Windows, or on another machine.
- YouTube playback of all 11 lectures today (the pages and players load; playback was checked on 27 Dec).
- Scanned PDFs (no OCR; the app says so).

## Added after this check (D63, the follow-up PR)

Four of the faults listed in `README.md` were fixed in a small PR on top of this one: Past-paper trends no longer counts
the made-up placeholder questions (FR-031 text unchanged; the row stays as it was), the four third-party sources get
distinct titles (a script, run by Ahmed on his batch file), and a draft submitted without a rubric reads in plain words.
Current affairs stays empty on a fresh demo, with the by-hand steps in `docs/runbooks/demo-setup.md`. No tracker status
changed, so the counts above still hold.
