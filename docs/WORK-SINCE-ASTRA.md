# The Aspirant | Engineering and viva report

29 December 2026 · BS Artificial Intelligence · Application revision `cf73bb27559dfe1ba606572f0d3d152e85bcdd23` · Branch `integration/the-aspirant`

The student can now ask a follow-up about one published reading, open the supporting text, complete practice and see different marking methods separately on Progress. The descriptive evaluator was preserved in this release. Codex checked the running local build on isolated data. Integration with a second repository, independent Astra testing and remote publication are separate from this local checkpoint.

[File-by-file changes](CHANGE-INVENTORY.md) · [24 Assistant probes and observed outputs](ASSISTANT-CHECKS.md) · [SRS source](SRS-SOURCE.md) · [Restart and validation](NEXT-ACCOUNT.md)

## 1. Where the history begins

The public repository starts after substantial development. No available commit states exactly when Astra took over. The first recoverable code baseline is the separate pilot root `f167644`. Comparing relative file names and SHA-256 digests after line-ending normalization matched all 899 source files from the original development folder. This bounds the change set without assigning every earlier contribution to one person or tool. The pilot, archive and GitHub graphs remain separate. The archive comparison establishes content differences only.

| From → to | Changed entries | What the evidence shows |
|---|---:|---|
| Development folder → pilot f167644 | 0 | 899 matching files including existing accounts, practice, evaluation, reading, analytics and service code |
| f167644 → 73e4c99 | 47 | Added pilot setup, coverage inventory, paper candidates and student review endpoints, repository and UI. Revised mock rules, retrieval, written feedback, private-record handling and evaluation checks. |
| 73e4c99 → 92aae4d | 45 | Connected local papers and curated catalogue manifests to study routes. Revised lecture playback, material administration, book and paper navigation, trends, student result projections and review visibility. Added portal verification. |
| 92aae4d → source-before.zip | 114 | Introduced launcher, rehearsal and defence checks, catalogue audit, learner-safe projections and revision prompts. Updated public, admin and student routing, screens, worker behavior, account operations and assessment safeguards. |
| Archive → 6625b77 | 27 | Added claim checks, revision preview, paired checks, Revision Desk, viva deck and demo verification. Revised result views, startup, feedback and release scripts. |
| 6625b77 → c951e8f | 53 | Descriptive scoring, assessment safety, student practice and result flows |
| c951e8f → 1fd586d | 44 | Progress, recommendations, cited retrieval and resource browsing |
| 1fd586d → d134a49 | 3 | Handover, SRS source and initial work log |
| d134a49 → cf73bb2 | 70 | Application and test changes in section 3. Git reports 825 insertions and 334 deletions. |

The net difference from `6625b77` to `cf73bb2` is 140 paths, 3,144 insertions and 808 deletions. Reproduce with `git diff --stat 6625b77 cf73bb2`. The documentation update follows this checkpoint. The earlier pilot also has a local test edit that checks diagnostic privacy. The equivalent check was already in the later source. No pilot edits or source archives were overwritten.

## 2. Prior application milestones

### 29 December · Assessment and student workflow

[c951e8f](https://github.com/moeezzafar000/CSS-Compass-Local/commit/c951e8f68f867303d402b4f5a7845dfa763fb5c6) changed 53 files, adding 510 lines and removing 256.

- Added and refined descriptive practice scoring, answer checks, assessment rules, semantic evaluation, writing limits, practice marks and feedback. Updated attempt snapshots, result projections, mock-paper handling, review and revision comparison.
- Updated student pages for setup, guided and writing practice, quizzes, marking modes, submission, history, results, feedback and revision. Updated home, routing, reading and catalogue presentation.
- Updated startup scripts and assessment documentation. Added regression coverage for scoring, limits, model failure, writing and results. See [AI-Assessment.md](AI-Assessment.md) for the assessment rules and their limitations.

### 29 December · Progress, Study Next, Assistant and library

[1fd586d](https://github.com/moeezzafar000/CSS-Compass-Local/commit/1fd586d0b57f5e1a32b25ea867970416d65a4e54) changed 44 files, adding 1,542 lines and removing 344.

- **Progress.** Scored guided responses and prompt estimates were missing or incomplete in reporting. Added distinct method groups, mark totals, comparisons, weekly trends, filter controls, question-type breakdowns and updated data after result completion. Kept objective and reviewer evidence separate from advisory writing estimates. The grading engine was preserved in this commit.
- **Study Next.** Introduced a prioritized recommendation, explanation, reading and practice actions, filters, saved recommendations and access to revision. Verified that the practice action selected the intended topic.
- **Assistant.** A paraphrase could select a meeting date over the political demand. Questions about the mover or significance could select background material. Revised ranking of eligible content and headings, added specific lead and support citations, improved outline point selection, draft suggestions and recovery when evidence is missing. Verified that a citation opened the published reading. The system still uses local retrieval and structured rules.
- **Library.** Added a searchable 53-section syllabus index with local file links and verified offsets, a separate Comparative Study of Major Religions reading list and papers, and repaired article and type search. Reconciled existing records with supplied sources instead of importing duplicates. Local files remain outside Git.
- **Presentation.** Updated routes, responsive cards, chart containment, headings, controls and links. Checked the main changed screens in light and dark themes at 390, 768 and 1440 pixels.

**Net difference from the first import through 1fd586d** covers 94 distinct paths, 2,049 insertions and 597 deletions. These figures use the endpoint diff because several files changed twice.

### Evidence from the previous application session

| Check | Recorded result | Limitation |
|---|---|---|
| Focused automated tests | 223 backend and 215 frontend tests passed | These were selected suites |
| Frontend quality checks | TypeScript, Vite production build and ESLint passed | Build reported a chunk-size warning |
| Real Assistant requests | Ten cases including two demand phrasings, mover, relevance, date, unrelated request, outline, incorrect draft date, unemployment and Aligarh | No general accuracy percentage or human examiner agreement was established |
| Live practice submission | Two objective answers worth 2/2 and guided writing worth 15/20 appeared separately as 100% and 75%. A preview kept one attempt and three results | Isolated test account only |
| Browser exercise | A separate saved submission displayed 2/2 and 5/20 as 100% and 25%. Followed a recommendation and opened a citation | The earlier run covered selected workflows |
| Resources | All 26 supplied paper files and the syllabus opened through the authenticated local API | External archive links were not exhaustively verified |
| Git | Original checkout and origin/main matched 1fd586d at the application checkpoint | Recheck after integration |

These results are transcribed from the handover at d134a49. The next sections report the current work and independent reruns.

## 3. Problems investigated and changes made

### Assistant

| Earlier observation | Cause and change | Current behavior |
|---|---|---|
| “Why was it significant?” lacked a subject. Passing a title alone could select a different account of the same event. | Added optional context_resource_id. The server restricts eligible current readings to the selected ID inside the requested topic and uses its own title to resolve short references. | The follow-up stayed with the Lahore reading. Without context it asks for a named subject. Changing topic or clearing the reading removes the restriction. |
| A writing question about précis returned no context. | A long example reduced the similarity of the passage. When ordinary retrieval finds nothing, the introduction may qualify if at least two focus terms all occur in the title and introduction and the title passes the model threshold. | The answer starts with reading the whole passage before shortening it. |
| Comparing two numbered provisions missed the source. | Retrieve a passage containing every referenced provision. A matching pair can qualify at the default setting. Prefer evidence for the other provision when choosing support. | Articles 141 and 142 returned distinct statements. Substituting 998 produced no citation. Provisions split across chunks may still be missed. |
| Imports and water-supply questions led with secondary effects. | Rank evidence by section, query intent, matching terms and nearby support. Avoid near-duplicate evidence and unrelated continuation. | The import lead describes local currency cost. The farming lead explains timing relative to the growing season. |
| Students needed to check draft advice and understand the citation. | Make outline evidence distinct, surface omissions and corrections, and carry the quoted text to the reading. Check the current body before showing that quote. | The 1957 draft received a March 1940 check. A denominator error received labour-force guidance. A changed reading can warn that the passage no longer matches. |

The model is local all-MiniLM-L6-v2. Its 384-dimensional vectors support semantic similarity. In retrieval, search current published text for the selected topic and model revision. Compute the maximum normalized dot product over query representations. Default threshold 0.45, with exact-title and verified provision exceptions as described in the source. Within a reading, add 0.09 per shared focus term up to five to select the chunk. Rank readings by exact title priority, similarity and a small title-overlap bonus. Rank sentences again for the requested task. The score is a ranking signal, never a probability of correctness. Explanations use extracts. Outlines and improvement guidance combine those extracts with structured rules. No model was trained and no general chat memory was introduced.

The topic index covers 51 readings and 101 chunks. A book link, video or PDF alone supplies no searchable prose. For example, the ijma question returned insufficient evidence. The next academic improvement is to review and publish source text for underrepresented topics, then test unseen questions against subject-expert judgments. A correct source link alone cannot prove a complete explanation.

### Progress, recommendations and practice

- The previous dashboard could show irrelevant method cards, empty comparisons and a confusing trend for sparse histories. It now shows active methods, marks and counts, a single-week summary, selectable time series for longer histories and an accessible list of weekly values. Missing observations remain gaps. Changes in percentage points compare two recorded weeks in the same family. A changed rubric suppresses that comparison.
- Filters now reject reversed dates before fetching. A reset, date shortcuts, practice history and a clear empty state make the next step visible. A comparison requires multiple subjects. Recommendations use the overall record and explain where to read or practise. A weak topic needs supporting attempts. There are no seeded performance values in the dashboard code.
- A backend regression test exposed a possible invalid semantic mark on an essay. Progress now rejects semantic and prompt marks for unsupported question types, including essay and précis. The mixed-data test now uses eligible descriptive and analytical questions. Separate negative cases check both excluded types and both methods. This changes reporting only. No stored evaluation or grading formula was rewritten.
- A request for five questions in one narrow topic returned three approved items. Setup now explains the upper bound. Quiz answers already survived refresh, but flags were kept only in component state. The browser now preserves valid flags in the current tab for the active attempt. Refresh and removal were exercised. An unfinished attempt did not change Progress.
- Lazy loading the Assistant reduced the measured main JavaScript asset from 504.87 to 496.46 kB on this build. This moved the entry below the build warning threshold. It does not measure total page speed.

### Product name, compatibility and contribution records

Updated the public shell, wordmark, navigation, titles, footer, health screens, API metadata, package files, scripts, readme, assessment notes, runbooks, catalogue and presentation. The existing viva HTML filename remains valid for launch links. Its eight slides use the new name, corrected practice example and local preview selector. Embedded historical captures are identified as archived. They may show earlier branding.

The installation keeps legacy folder names, environment keys, identifiers, database names, source IDs and existing URLs that callers depend on. Startup can reconcile the team publisher label on managed catalogue records. No destructive migration was added. The original learner database was outside all testing. The preview has its own web, API, MongoDB, account file and storage.

The assistant-specific contributor file became [CONTRIBUTING.md](../CONTRIBUTING.md). Removed obsolete tool instructions and retained engineering conventions. No active Claude runtime dependency was identified. Historical attribution, evaluation provenance, commit authorship and data fields such as wording_by stay intact. No collaborator, GitHub App, credentials, history or access controls were changed.

## 4. How to explain the system in a viva

1. **Authentication and ownership.** React calls the versioned FastAPI API. The server checks the session, role, request protections and record owner. Hiding a UI button alone does not enforce access. Student projections omit private rubric targets and internal checks.
2. **Practice and revision.** An attempt snapshots the relevant questions and scoring basis. Objective items use keys or deterministic rules. The worker processes eligible writing, stores an evaluation revision and exposes a student-safe result. A preview can compare a revised response with its original without replacing the submission. Review and appeal preserve their separate state transitions.
3. **Descriptive evaluation.** Guided scoring multiplies available marks by supported rubric weight divided by total rubric weight. Semantic similarity proposes matches. Evidence and contradiction checks constrain credit. Prompt-only assessment uses relevance, distinct support, reasoning, examples and repetition rules. Its cap is 80%, or 25% for a single unsupported claim. Unscored writing remains pending or unmarked. See [assessment rules](AI-Assessment.md).
4. **Progress.** The newest valid evaluation of a completed attempt contributes to its score family. The percentage is 100 × total earned / total available. A 2/2 quiz and a guided 5/20 answer appear as 100% and 25%. Adding them into one headline percentage would obscure their different evidence. An unmarked essay adds no artificial zero.
5. **Study Next.** Use up to five recent distinct questions per topic and method, using objective and reviewer evidence. With normalized marks x, compute (1 + sum of x) / (2 + n). Require at least three distinct items for a label. Below 0.50 needs practice and at least 0.75 is strong. The prior reduces the effect of a single attempt. Rank eligible resources by 0.6 × need + 0.3 × type match + 0.1 × unopened. A neutral starting value is internal. Advisory writing estimates do not establish mastery.
6. **Past papers.** Historical ranking uses 70% paper frequency and 30% recency-weighted frequency with one occurrence per subject-year. The recency weight is 1 / (1 + latest year − paper year). It describes past coverage and cannot predict a future paper.
7. **Evidence and limitations.** Open a citation, inspect its passage, then ask an unsupported question. Explain why declining is preferable to an unsupported statement. Show how model failure, missing evidence and an unmarked answer differ.

## 5. Verification on the isolated installation

Codex conducted this run on Windows with Python 3.12, Node 22 and MongoDB 8.0.38. The preview used ports 5196, 8036 and 27196. Backend automation used a different disposable MongoDB on 27197. A separate Astra runner was unavailable. No claim of complete manual coverage is intended.

| Test layer | Observed result | Qualification |
|---|---|---|
| Backend regression | The broad run had 1,759 passes, 15 skips and one failure. The corrected analytics, Assistant and retrieval selection passed 101 tests. The model and recovery selection passed 69. | The final collection contained 1,835 tests. Across overlapping runs 1,820 distinct tests have passing evidence and 15 were skipped. This is a reconciliation, not one clean run of the whole final tree. |
| Skips | 14 require mongodump and mongorestore, one checks POSIX permissions. | The MongoDB server was installed without those Database Tools. |
| Frontend | Final standard run passed 409 tests across 46 files. One opt-in test passed separately against the running API. TypeScript, ESLint and production build passed. | Earlier wording, filter and lazy-chart timing failures were addressed before rerunning. The live portal test uses a simulated DOM. |
| Assistant | 24 probes across Pakistan Affairs, Current Affairs, General Science and Ability, English and Islamic Studies. 18 supported, six declined. All checked quotes matched their cited passages. | This small targeted set cannot yield a general accuracy statistic. |
| Failure and recovery | Disabled-model test returned HTTP 503 MODEL_UNAVAILABLE. The enabled API returned OK. Worker reported model and search ready. | Tested a controlled configuration change, not every possible outage. |
| Release workflows | Owner and role checks, revision, appeal, conflicts, privacy, repeated submission, draft through withdrawal and restoration, rejection, and 13 additional evidence checks passed. | Automated API/state checks included six 100-mark, 180-minute mock configurations. The script completed them without waiting three hours each. |
| Portal inventory | 279 unique published materials, 264 admin questions, 13 rubrics. Opened 23 mapped PDFs and four additional reading files including the syllabus. Zero reported file failures. | The live portal traversal opened student and admin material routes. External providers and links were not exhaustively tested. |
| Database recovery | A separate BSON copy of 20 test collections and indexes, excluding sessions and worker state, restored the eight earlier attempts. Sign-in and a saved bookmark were checked. | This is a QA restore exercise. The official dump/restore workflow remains unverified. |
| API surface | Running OpenAPI described 78 paths and 91 operations. | Inventory gives scope. It does not count executed cases. |

### Browser evidence

- Registered a disposable account, used student and administrator sign-in and logout, navigated the main student routes, opened a cited passage, bookmarked a reading and refreshed it. Inspected answer reviews, questions, materials, rubrics, paper inventory, catalogue, news, analytics and users in Administration.
- Submitted two correct objective answers and one written response. One completed attempt and three answers yielded 7/22 raw marks with the 2/2 and 5/20 method split described above. Checked empty history, scored history, invalid date order, reset, seven-day view and the recommendation leading to Pakistan Affairs, Freedom movement.
- Inspected key screens at widths 390, 768 and 1440 in light and dark themes. No horizontal overflow was observed in those samples. Smaller samples covered individual resource and management screens. The browser check did not manually exercise every button at every breakpoint.
- Automated coverage adds validation, missing evidence, access control, mock section locks, review state and privacy checks. Remaining manual work includes exhaustive keyboard and assistive technology review, every form combination, live external feeds, full administrator mutation coverage in a real browser, and testing a clean installation on another PC.

## 6. Integration and release boundary

The original checkout was read-only to this session. A full-history working copy was used, starting at d134a49 with the same origin. The original checkout and its learner data were left in place. The pilot archive identifies earlier project work. It has no verified identity as the second team repository. The other identified working copy shares this origin. No merge, conflict resolution or change to main is claimed.

The local publication target is the non-forced branch `integration/the-aspirant` on [the supplied origin](https://github.com/moeezzafar000/CSS-Compass-Local). A remote release requires verifying the remote SHA. Once the other repository and branch are identified, compare both tips and their merge base, inventory unique files, preserve both histories, resolve overlapping contracts and rerun this matrix. Append the integration hashes and any remaining issues to this report and update the SRS at that point.
