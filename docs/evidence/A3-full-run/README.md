# A3 evidence: full demo run on the finished stack (28 December 2026)

A technical run by an AI (Claude) driving real Google Chrome with Playwright. **It is not a trial by students or by
Ahmed**, and it says nothing about how accurate the feedback is.

Version run: `feat/M03-past-paper-practice` at `9c37bb4` (PR 88, the top of the unmerged stack of PRs 75 to 88), with the
fixes of this branch added on top (D61, D62, two tests, the demo script and tracker). Machine: Apple M1, 8 GB, macOS,
MongoDB 6.0.4, Chrome. Real MiniLM (`SEMANTIC_MODEL_ENABLED=true`) and the news classifier
(`NEWS_CLASSIFIER_ENABLED=true`), both set by `backend/scripts/demo.sh`.

## Isolation

- Database **`css_compass_stackrun_demo`**, made by `demo.sh` with the new `DEMO_DB_NAME` setting. `css_compass` and
  Ahmed's demo database `css_compass_a3_demo` were not read or changed. The folder's own `backend/storage/a3-demo/` (this
  worktree, ignored by Git) held the files and logs.
- The content came from a **copy** of the five batch folders in `backend/storage/content-batches` and the news model
  `news-classifier.npz` (both are only on Ahmed's Mac, not in Git).
- The batch `2026-12-28-writing-practice` has no approval in Ahmed's folder. In the **copy only** I added an
  `approval.json` that says it is a throwaway test approval, so the 131 questions could be shown. They are **drafts** in
  Ahmed's folder and stay drafts until he approves them. A second throwaway database loaded without that file confirmed
  all 131 stay `DRAFT`; it was dropped.
- Test inputs that I made up, all in the throwaway database only: a small **synthetic PDF** (`checks/synthetic-test.pdf`,
  three made-up sentences), **five synthetic feed items** (`checks/news_feed_import.py`, headlines start with
  "Synthetic test:" and are not real news), a test subject, topic and source in the catalogue, and two paper-inventory
  entries (2022 "not available" with the real reason, and 2024 "held, 8 questions", **a test number, not the real count**).

## Result: all 13 driver steps pass (demo script steps 1 to 16, including 11 to 14)

`run1/summary.json` and 26 screenshots at 1366 px. Submit to result about 4.1 s both times; the first assistant answer
about 9 s (model load), the next 1.6 s. `rehearsal.mjs` is the driver, changed for the real content (it answers the two
real multiple-choice questions). Run 1 is the first clean run of the stack; a first attempt failed only because the driver
still answered the old placeholder questions, which left an open attempt, so the database was reset and the run repeated.

| Demo script step | Result |
|------------------|--------|
| 1 to 3 sign in, practice set, answer four questions | Pass. Four questions: two real multiple choice, one short, one written. |
| 4 to 7 submit, concept feedback, tabs | Pass. 2 detected, 0 uncertain, 2 not detected. Both missed points show **Study this concept** and **Open reading** links to real notes. |
| 8 progress | Pass. "4 of 36 questions attempted", AI coverage "No data yet". |
| 8b Study next, **Review these concepts** (new) | Pass for a second student (`checks/e5.mjs`): two cards, three notes linked, each link opens its note. |
| 9 to 10 library, note, save, bookmarks | Pass. Nine notes. The note shows the date of the load, not "27 Dec" (script fixed). |
| 11 to 14 practise again, fuller answer, feedback, progress | Pass, **first time with real content**: 2 detected, 2 uncertain, 0 not detected; objective marks 100% from 6 answers; the question-type chart and "No data yet" as the script says. |
| 15 to 16 assistant | Pass. "3 approved passages", the Lahore Resolution note first at "Match 0.65"; the Brazil question gives "Insufficient evidence". |
| Lectures | All 11 lecture pages open with a YouTube player (not played again). |
| Past papers | The 19 entries list. |

Browser and server problems: none except the expected `401 GET /api/v1/me` on the sign-in page. API and worker logs: 0
errors, 0 server (5xx) answers.

## Tonight's new features (`features/`, `checks/`)

| Feature | Result |
|---------|--------|
| Missed point to note, "Review these concepts" | Pass (above). After a fuller answer the list is empty, as designed. |
| PDF text in search and the assistant | Pass. The synthetic PDF was uploaded as admin, submitted and approved. A student's search for a phrase that appears only inside the PDF found the note, and the assistant quoted it with "Match 0.61". The upload took a text layer; scans are not read (no OCR). |
| News classifier really runs | Pass. With both switches on, four test headlines were sorted with `classifier_version news-minilm-3` and a confidence (for example ECONOMY 0.95, NOT_RELEVANT 0.96). **Both `NEWS_CLASSIFIER_ENABLED` and `SEMANTIC_MODEL_ENABLED` are needed**: with only the first, the keyword rules sort silently. Through the real import code, five synthetic items were kept, two were held (one low confidence, one not relevant), and the admin screen shows "Model's best guess: Governance (98% confident)". |
| News linked to CSS subjects | Pass. After a reviewer approved two items, a student saw "Related subjects: Pakistan Affairs, Current Affairs" (Governance) and "Current Affairs, General Science and Ability" (Environment), as links. The links are a fixed table (D46), not AI. |
| Related lectures on a note | Pass on *Inflation and household purchasing power* (Economy of Pakistan): the lecture is listed and opens. The Freedom movement notes correctly say there is none. |
| Admin: subjects, topics, sources | Pass. A subject, a topic and a source were added; a duplicate code was refused. |
| Admin: paper inventory | Pass. A paper marked unavailable needs a reason; both entries listed. |
| Past-paper writing practice | Pass. Student wrote and submitted: "Not marked (writing practice)", only length and layout checks, never a mark. |
| Draft from template (admin) | Pass. A draft was created; submitting it without a rubric is refused with a field message (shows the raw field name `rubric_version_id`). |
| Essay in a practice set | Pass. "Not marked automatically", writing checks only; multiple-choice marks kept; "No total yet". |

## Run 2 on the final code, and a restart

After the last code change (D61, D62 and the two new tests) the demo was reset and the same driver run again:
`run2/summary.json` and 26 screenshots, **13 of 13 steps pass**, submit to result 4.1 s both times; the only browser
message is the expected `401` on the sign-in page; API, worker and frontend logs hold 0 errors. Then the launcher was
stopped and started again with `--no-reset` (the database was **not** restarted): the same 2 attempts, 98 resources, 309
question versions and 5 users were there, and the API answered through the proxy. This shows data survives an API and
worker restart. It is not the kill-during-a-save test (still listed in `SRS-check.md`).

## Full suites on the final code

MongoDB 6.0.4, Apple M1: backend **1,794 passed** (25 min 12 s, including the new `test_assistant_hostile_text.py`
and `test_catalogue_counts.py`); frontend **397 passed**; `ruff check`, `ruff format --check` and ESLint clean. MongoDB
8.0 and Windows were not run.

## Faults found

Fixed here (with tests, one PR): see the PR. In short:

1. **The MiniLM model was not pinned** (D61). Fixed: `MODEL_REVISION` in `app/ai/encoder.py`, test
   `tests/unit/test_encoder_revision.py`; the 19 real-model tests pass at that revision, also offline.
2. **A subject's or topic's content count stayed behind after an admin published** (D62). Seen in the run: Pakistan Affairs
   stored 137 with 138 published. Fixed: `repositories/catalogue_counts.py`, test `tests/test_catalogue_counts.py` (fails
   without the fix).
3. The demo script was out of date (the "Approved 27 Dec" date, the removed "Subject ID" box, the missed-point list, real
   notes and lectures). Fixed. `demo.sh` can use another database name (`DEMO_DB_NAME`) so a rehearsal on another copy
   of the code cannot touch Ahmed's demo data.

Not fixed, for Ahmed to decide:

4. **Past-paper trends show invented history.** The page counts any published question with a past-paper year. In the demo
   that is six made-up placeholder questions ("Pakistan Affairs 2021 Q1" and so on), not the 19 loaded papers. The demo
   script now says not to open it. A fix needs a choice: strip the year from the placeholder fixtures, or loaded papers
   need real question records (SP-01).
5. **Four sources have the same title** ("Topic summaries made from a third-party copy, not confirmed by FPSC"), so an admin
   cannot tell them apart in the lists. Rename them by paper in the new catalogue screen (no code change).
6. **Current affairs is empty on a fresh demo** (feed off). Not a fault, but the page looks unfinished; the script says so.
7. The draft-submit refusal shows `rubric_version_id: This field is required.` rather than a plain sentence.

## Not covered

The built-in news feed (no permitted feed), a student phone, MongoDB 8.0, Windows, a second machine, real students, a
subject expert, scanned PDFs, YouTube playback of all 11 lectures (embeds only), the Past-paper trends page with real
paper records.
