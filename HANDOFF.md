# The Aspirant · continuation and verification

> Historical handover from 28 December. For the current code, ports, marking policy and test status see [the latest handover](docs/NEXT-ACCOUNT.md) and [work report](docs/WORK-SINCE-ASTRA.md). Paths and earlier test results below describe that checkpoint only.


**28 December 2026 · Air University Islamabad · BS AI**  
**Current project** — `C:\Users\Zafar Iqbal ASJ\Documents\Codex\2026-12-28\new-chat-8\CSS-Compass-Local`  
**Evidence** — sibling folders `..\outputs` and `..\work`. All paths below are relative to the project unless noted.

## Immediate next action

Check whether http://127.0.0.1:5189/login is running. The launcher was restarted after the final English composition edit and the worker reported loaded. Verify the live paper preview first. The isolated test mongod on 27139 may already be running. Check its dbPath before reusing it. After the integration crawl recorded 279 opens, the second test installation was isolated in ../work/qa2-db and ../work/qa2-storage. The final clean demo had two accounts, zero attempts and zero activity events. Avoid running a crawl or submitting test work on that presentation database. The HTML gallery and CSV evidence are in ../outputs. No new full-suite run is claimed.

## Start here in the next chat

Continue in **new-chat-8**. Do not start over, modify new-chat-6, access D drive, change the team's repository or connect a remote. Do not copy or replace a learner database. The original new-chat-6 folder was read-only for this session. The handoff allowed one local copy, so implementation and testing used the independent working tree above. It is a source copy without the team's Git history. The pre-change archive is `..\work\source-before.zip` with 939 source files. Read PILOT.md, this file, the original CSS_Compass_Implementation_Handoff.md and CSS_Compass_Test_Report.html. The original handoff and the original 275-entry report are baseline evidence. The refreshed results below supersede them only where rerun.

First preserve the current source again if making further changes. Use the current files as the baseline. Keep secrets, runtime, .venv, node_modules and storage out of any source checkpoint. Start the included installation with `.\Start-Pilot.cmd`, get the locally generated passwords with `.\Logins.cmd`, open [The Aspirant](http://127.0.0.1:5189/login), and stop with `.\Stop-Pilot.cmd`. See PILOT.md for ports, prerequisites, model pin, diagnostic logs and a five-minute walkthrough. The startup commands are unchanged. Keep exam data, test storage and model caches on this computer.

## What changed

| Area | Implementation and evidence |
|---|---|
| A1 and B1–B3 | Shared page shell, navigation, responsive student and public views, dashboard with next actions, practice setup, answer review tabs, material lists, written guidance, assistant, recommendation and progress views. Past-paper links retain filter context. Cards, tables, controls and states share the same styles. The gallery includes five screen pairs at two widths. |
| A2 | Student result allowlist, quote offsets in the student's own answer, publication checks for readings, hidden rubric and scoring diagnostics, private review fields, assistant citations, filtered analytics and recommendation responses. A submitted MCQ retains its correction and explanation. Private short-answer keys and numeric tolerance stay server-side. Tests observe the actual service result and assert the public projection separately. |
| A3 and B4 | Shared reviewer layout, overview, editorial counts, queue and recent edits, heartbeat and search status. Material filters retain rapid changes. Paper followed by Published showed 62 matches on page 1 of 4. Chart and reviewer screens load on demand. Main build entry fell from the handoff's 1,019.73 kB (289.36 gzip) to 491.82 kB (144.23 gzip). Other chunks still load as required. |
| C1 | Frozen rubric and evidence preserved. The worker evaluates sentences, detects potential contradictions, limits unsupported guidance and routes ambiguity to revision or human review. Forty revision prompts cover ten local Pakistan Affairs and Current Affairs exercises. New Lahore checks cover meeting dates, selected actors, comparison clauses and negation. These are narrow checks. A missing warning does not certify truth. |
| C2 | Retrieval stays local and topic-scoped. Extractive lead sentence, source links, structured outline, up to three prioritized draft suggestions and no-context fallback. The demand question originally surfaced a 1935 Act background sentence. The rerun led with the requested arrangement of Muslim-majority areas. No external LLM receives drafts. |
| C3 | Four new link-only readings cover the Lahore Resolution, UN Charter, SDG 6 and planetary seasons. Seeded 60 notes, 116 books, 18 articles, 23 videos and 62 papers across six subjects. Only 23 papers have question mappings, covering 169 questions. The index reported 51 resources and 101 chunks on a fresh start. Unmapped papers do not become verified question trends. News feed URL is opt-in. No headlines were fabricated. |
| C4 | Separate local rehearsal supplement in data/catalogue/rehearsal.json with deterministic question IDs. All six layouts ran through preview, start, submission and completion. The GSA objective subtotal can no longer appear as the overall score while written work is pending. Every rehearsal is 180 minutes, nominally 100 marks. They are school practice simulations awaiting academic approval. |
| D1–D4 | Tracked Windows launcher, safe isolated MongoDB runner, repeatable live and AI scripts, checkpoint, screenshot gallery, content and source audits, test notes and this continuation. |

## Rehearsal coverage

| Paper | Choices tested |
|---|---|
| Essay | Attempt one of ten topics. No automatic essay mark. |
| English Precis and Composition | Twenty objective items and six required writing tasks. |
| General Science and Ability | Twenty objective items. Choose two of four science and two of three ability questions. |
| Current Affairs, Pakistan Affairs and Islamic Studies | Twenty objective items plus four of seven written questions per subject. |

The reference basis is the [FPSC previous question papers listing](https://www.fpsc.gov.pk/Schedule?section=Previous%20Question%20Papers/CSS), accessible prior papers and the existing catalogue mappings. Source URLs and distinctions are in data/catalogue/past_papers.csv, topic_mapping.csv and the resource audit. Current-year direct PDF access was incomplete. Do not label the supplements as approved bank items or fully verified official 2026 papers. Keep quick practice available.

## Verification record

- The first backend run reported 1,735 passed, 60 failed and 15 skipped out of 1,810. The 60 failed cases passed together after fixes in 42.73 seconds. The original failure log is ..\work\pytest.txt. The exact rerun log is fix3.txt. Superseded diagnostics fix1.txt and fix2.txt are not release results. A single full green post-change run has not been established.
- A wider rerun stalled on Windows test upload directory permissions. The fixture now creates its own sibling upload directory. The replacement run logged 135 passes and one failure in test_precis_weights while the composition code was being edited (regression2.txt). The final fresh run of tests/unit/test_pilot_safety.py passed all three tests (lastcheck.txt). First recheck the live six-paper preview and the English submission workflow after this final change. An extra précis must never displace comprehension or language tasks.
- Formatting, TypeScript, ESLint and production build passed. The final frontend run passed 402 tests. The opt-in integration test passed separately with VITE_ALL_RESOURCES=1. See checks.txt, vitestFinal.txt and liveFinal.txt.
- The live portal script checked 279 unique published resources with both roles, 264 question records, 13 rubrics, topic filters, lectures, related materials and inventory. No endpoint failures in ..\work\portal.txt. There were no approved local PDFs to open. The React integration test checks rendering, selected filter actions and link structure. It cannot certify every control or external destination.
- Mutating tests used an isolated disposable installation. Logs finalQA.txt and assistantClean.txt cover all six mock layouts, date contrast, owner isolation, review, appeal, original plus revision, duplicate submission, conflict checks, explain/outline/improve, bad inputs, off-topic refusal and student privacy. A separate lifecycle check covered editing, approval, withdrawal, restoration and rejection. The synthetic MongoDB files and generated QA storage were moved to ..\work\qa-db and ..\work\qa-storage only after the test instance stopped. Keep these private. A fresh installation with newly generated logins was started.
- Browser checks covered 390, 768 and 1440 px widths on five screens without horizontal page overflow. Twenty JPEGs are embedded in the gallery. Feedback tabs, sign-out and combined reviewer filters were exercised. The gallery contains synthetic records only. Counts differ across screens because test data changed during the run.
- The original 36-case synthetic probe passed 34. Mixed dates and an incorrect mover were missed. After changing the narrow rules, 36 of 36 passed with a 36.5 ms median warm evaluation in that run, excluding initial model load, worker polling and HTTP. This is a development check with repeated cases. No human grading accuracy or superiority claim is supported. The paired TF-IDF and MiniLM comparison is in AI_comparison.csv. Use the optional experiments dependency group alongside semantic for scikit-learn.
- Resource_checks.csv covers 226 distinct destinations in published materials and source records. 13 returned PDFs, 22 returned readable pages, 189 fetches were inconclusive, and 2 remained unverified. A response is not proof of correct title, year, license or video playback. No blocked fetch was treated as a dead link. Topic_coverage.csv records subject, topic and year gaps. Of 32 topics, 22 have fewer than two linked notes and 15 have no linked video. This includes cross-topic links and says nothing about independent quality review.

## Next work, in priority order

1. **D1 and D2** — Review the latest logs first. Rerun the complete backend suite with the safe runner below. Locate the official MongoDB Database Tools for Windows and run the 15 skipped dump and restore tests only against disposable storage. Confirm uploads and records restore together. Exercise the declared Node 22 environment. Recheck missing model, port conflict, missing database and restart recovery with a disposable in-progress answer.
2. **C1 and C2** — Start from scripts/defence_checks.py, scripts/viva_comparison.py and scripts/m05_compare under backend. Freeze the test protocol in PILOT.md before obtaining independently reviewed answers. Extend source-backed checks beyond Lahore. Review uncertain answers, alternatives and false alerts with qualified reviewers. Leave numeric descriptive marks disabled. Test draft privacy and every citation after editorial changes.
3. **C3 and C4** — Independently verify the unresolved destinations, playback, licensing, title, paper and year. Use the approved local-paper manifest and hash checks only where permitted. Review 39 unmapped papers. Check 2026 FPSC instructions directly, including section deadlines and composition mark splits, and get academic approval for all supplemental items. Test exact time boundaries, reload and expiry. Verify an allowlisted current-affairs feed and editor workflow. Extend the four-link insert preview into a complete field-level migration preview with editor conflict reporting before changing any existing deployment.
4. **A1–A3 and B1–B4** — Continue the original report row by row with disposable accounts. Recheck keyboard, dark mode, history, narrow tables, rapid filters, edit forms, bookmarks, stale states, role changes, account deletion and errors. Verify every button manually or with assertions about the resulting state. Do not treat a route visit as a control test. Keep missing data visible.
5. **D3 and D4** — Update these results after every fix. Keep ..\outputs\CSS_Compass_Release.html, the latest handoff, coverage and source reports together. No public deployment or team push was authorized.

## Repeatable checks

In a separate terminal at the current project root start only the isolated test database below. Verify that the dbpath is the dedicated sibling work/testdb. Never point test fixtures at a pilot or team database. The test runner checks the actual server storage path before pytest starts. It uses the database css_compass_regression_test and drops it on exit. Never run two suites on that server at once.

```powershell
New-Item -ItemType Directory -Force ..\work\testdb
.\runtime\mongod.exe --bind_ip 127.0.0.1 --port 27139 --dbpath ..\work\testdb --wiredTigerCacheSizeGB 0.25 --logpath ..\work\mongotest.log
```

In another project terminal run the following. Stop the separate mongod with Ctrl+C in its own terminal after the suite finishes.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -B -m scripts.windows_tests
.\.venv\Scripts\python.exe -B -m scripts.defence_checks
.\.venv\Scripts\python.exe -B -m scripts.viva_comparison
.\.venv\Scripts\python.exe -B -m scripts.catalogue_audit
Pop-Location
Push-Location frontend
node node_modules/typescript/bin/tsc -b
node node_modules/eslint/bin/eslint.js .
node node_modules/vite/bin/vite.js build
node node_modules/vitest/vitest.mjs run --pool=threads --maxWorkers=2
Pop-Location
```

Only on a disposable pilot with its own generated credentials, run backend module scripts.check_portals, then in frontend set `$env:VITE_ALL_RESOURCES='1'` and run `node node_modules/vitest/vitest.mjs run --pool=threads --mode pilot-live src/test/portals.live.test.tsx`. The mutating backend module scripts.verify_release requires `$env:DISPOSABLE_COMPASS='I_CREATED_THIS_TEST_INSTALL'`. It registers accounts, publishes test content and submits attempts on port 5189. Do not run it on the presentation database or any database with real learners. For the four-link preview, run from backend with `$env:MONGODB_URI='mongodb://127.0.0.1:27129/css_compass_fyp_local'` and `.\.venv\Scripts\python.exe -m scripts.catalogue --preview`.
