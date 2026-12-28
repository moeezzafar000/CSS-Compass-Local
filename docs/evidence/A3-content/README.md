# Demo content load, 27 December 2026

Database: `css_compass_a3_demo` on Ahmed's Mac (MongoDB 6.0). `css_compass` was not touched.
The content files hold answer keys and are not in Git.

## Approval

Four batch approvals, all from Ahmed on 27 Dec 2026. No item-by-item review, second reviewer or Islamic Studies
expert check is recorded for any of them.

1. Drafted notes, MCQs and lectures: "they are checked", go ahead. The review workbook's doubt check had covered
   40 of the 120 MCQs and 12 of the 36 notes.
2. The 15 Freedom movement and Ideology notes: he replied "approved" after they were listed with their weaker
   sources (some rest on Wikipedia, a Google Sites page or a blog).
3. FPSC-confirmed past papers: "Show them" on a decision card that said nobody has human-reviewed the summaries.
4. The four papers with no FPSC original: "add them if theya re matching".

## Load

- Dry run of the first batch through `scripts.seed --dry-run` (empty database name): 36 + 11 resources,
  120 questions, no problem found.
- `scripts.demo_reset`, `scripts.load_content`: 201 items published (81 resources, 120 MCQs), 44 placeholder
  items withdrawn.
- Search index: 51 notes, 101 chunks. Browser checks showed the assistant quoting first a note's reference list
  and then a past paper's question list instead of the passage that answered, so neither is indexed now (D35,
  chunker version 2, with tests).

## Past papers

| Listed as | Papers | Checked |
|-----------|--------|---------|
| FPSC source | PA 2016-2020, 2023-2025; CA 2016-2020, 2024-2025 (15) | Each link returned a PDF on 27 Dec 2026. 2016-2020 are the Internet Archive's copies of the FPSC files. |
| Third-party copy, not confirmed by FPSC | PA 2021; CA 2021, 2022, 2023 (4) | Each link returned a PDF. CA 2022 questions 4 and 5 are left out (copies disagree on their order). |

PA 2022 is not listed: its FPSC link answered 404. The entries are topic summaries, not the papers' wording, and
no past paper became a practice question. Summaries were prepared and compared by other project threads; this
load did not recheck them against the PDFs.
- Nothing was loaded into `css_compass`.

## Fixes to the nine flagged MCQs

| ID | Change |
|----|--------|
| CA-001 | Two obviously wrong options replaced with plausible institutions. |
| CA-004, CA-021, CA-022, PA-018, PA-019, PA-022 | New made-up numbers, so the note no longer gives the answer. |
| CA-008 | Made-up round numbers instead of a real figure mixed with an invented one. |
| CA-017 | Reworded so it stays true after 31 December 2026. |

Also: an "AI-drafted" line on every note; one unchecked section number removed from note PA-05-3.

## Lectures

12 links checked with YouTube's public lookup: all exist. 11 loaded and each started playing in the app's
lecture page (player state "playing"). `egU3zAl6C5E` (LEC-CA-03-1) is a Spanish video listed under an English
title, so it was left out.

## Browser check (built-in browser, local demo)

Notes list and note page; practice on Pakistan Affairs, Freedom movement (4 questions, both MCQs and the short
answer marked, written answer A: 2 detected, 0 uncertain, 2 not detected, as before); progress; study next
(suggests loaded notes); lectures. After the later approvals: nine Freedom movement notes listed; the Lahore
Resolution note opened and saved; past papers list (19 of 19) and the CA 2022 entry; assistant "Why was the Lahore
Resolution important?" (3 passages, Lahore note first, 0.65), off-topic question refused, Constitutional
development question (0.50). Demo script steps 11 to 14 were not run again.

## Tests

The full backend suite was not completed on this Mac: MongoDB crashed ("Too many open files") while several test
runs overlapped. The tests that touch this change were run locally; CI runs the full suite on MongoDB 6.0.

## Not covered

Windows, MongoDB 8.0, a fresh clone on another machine.
