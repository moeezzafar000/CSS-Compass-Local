# The Aspirant | Source material for the Software Requirements Specification

**The Aspirant · Version 1.0 technical reference** · 29 December 2026 · BS Artificial Intelligence final-year project · Pakistan CSS competitive examination preparation · Local application revision `cf73bb2`

This is a technical reference for drafting the university SRS. The requirements below describe the observed implementation or identified acceptance criteria. Reconcile them with the approved proposal, university format, existing FR identifiers and the source revision being submitted. The local identifiers here are drafting aids. The exact team roster, registration numbers, supervisor, sponsor, ownership split, approval signatures and institutional template require the team's authoritative records.

## 1. Problem, objectives and boundary

A CSS aspirant needs to find relevant resources, practice objective and written questions, interpret feedback, decide which topic to study next and distinguish historical paper trends from individual performance. The system connects these tasks through subject, topic, question, rubric and resource records. Administrators curate material and review publication. Authorized reviewers can handle requests for feedback.

The product provides formative support. It does not issue FPSC marks, predict the next exam, guarantee correctness, certify mastery or replace a qualified examiner. Internet access may be needed for external material. A PDF link does not imply full-text search. The current Assistant uses retrieved text and structured guidance. Do not claim a cloud chatbot, autonomous essay author, live web research, OCR pipeline, fine-tuned foundation model or measured examiner-level accuracy without new evidence.

## 2. Actors and permissions

| Actor | Main goals | Authorization boundary |
|---|---|---|
| Visitor | View public pages, register and sign in | No private attempts, learner history or admin records |
| Student | Study, save materials, attempt questions, revise, seek feedback, view own progress and recommendations | Student-only routes and ownership filtering |
| Administrator | Manage content, versioned questions and rubrics, sources, files, inventory, users and platform analytics | Server checks ADMIN |
| Authorized reviewer | Claim and handle answer reviews subject to workflow rules | An ADMIN with reviewer_capability, not a third stored role |
| Worker and scheduled jobs | Process submitted work, maintain search and report health | Internal processes, not interactive student accounts |

Verify guards in `backend/app/api/deps.py`, `services/auth_service.py` and `schemas/user.py` under backend/app. Include the student, administrative and reviewer boundaries in the use-case diagram.

## 3. System design and external interfaces

| Component | Implementation and contract |
|---|---|
| Browser | React 19, TypeScript, Vite, React Router, TanStack Query, Tailwind CSS and Recharts. Node 22 is required by the frontend manifest. Routes live in frontend/src/AppRoutes.tsx and features/admin/adminRoutes.tsx |
| HTTP API | Python 3.12, FastAPI, Pydantic, Uvicorn. Versioned prefix /api/v1. Route dependencies enforce access. Services implement policies. Repositories use PyMongo |
| Persistence | Local MongoDB, versioned documents, saved attempts and evaluations, activity, search chunks and worker state. Uploaded files and local PDF files have separate storage |
| Assessment and retrieval | spaCy, NumPy and optional sentence-transformers with all-MiniLM-L6-v2, producing 384-dimensional embeddings. Model cache and worker readiness matter |
| Other sources | Local FPSC syllabus, paper files with pinned hashes, external book catalogues, article and lecture links, optional configured news source. Record resource provenance and availability |
| Operations | Windows launcher, separate API, worker, MongoDB and web processes. Review launcher/start.py and docs/runbooks/backup-restore.md. Verify actual ports, dependencies and backup procedure on target installation The isolated preview binds web 5196, API 8036 and MongoDB 27196 with separate storage. The original installation uses 5189, 8029 and 27129. |

Follow one request from the route component to the TypeScript API client, FastAPI dependency, schema, service and repository, then back through the student-safe response. For asynchronous evaluation, add the submitted attempt, worker, evaluation revision, client refresh and updated analytics. Use the running OpenAPI schema and Python route definitions to complete the interface appendix. Avoid copying credentials or private payloads.

## 4. Functional requirements and traceability

Each row gives a candidate requirement, the main source and an observable acceptance test. Paths in the source column are relative to backend/app unless marked as frontend.

| ID | Required behavior | Source | Acceptance |
|---|---|---|---|
| AUTH-01 | Register, authenticate, sign out, manage profile, change password and request account deletion | api/auth.py, api/me.py, services/auth_service.py | Invalid login fails. Signing out invalidates access. Test account lifecycle only on disposable accounts |
| LIB-01 | Browse published subjects, topics and study resources. Search and filter by relevant type and subject | api/study.py, frontend features/materials | Article-only filter works. Unpublished entries stay hidden |
| LIB-02 | Open books, past papers, searchable syllabus sections and the alternative paper list with provenance | services/local_papers.py, data/catalogue/reading-files.json at root, frontend SyllabusPage.tsx | Match page offsets and correct file. Reject altered local files. Label unverified archives |
| LIB-03 | Manage bookmarks and learning activity | api/bookmarks.py, api/me.py | Saved material persists for its owner and is absent from another account |
| NEWS-01 | Browse published current affairs and administer article sources and review | api/news.py, api/admin_sources.py | Approved content appears and unpublished content stays private. Check unavailable feed state |
| VIDEO-01 | Browse lectures, chapters and related material | api/lectures.py | Detail opens the selected item and preserves correct links |
| TREND-01 | Compare historical topic appearances by subject | api/trends.py, services/trends.py | Repeated tags within a paper count once. Show denominator and historical scope |
| PRA-01 | Discover available questions, configure practice and start supported mock papers | api/coverage.py, api/mock_papers.py, api/attempts.py | Match available subject and topic. Handle insufficient inventory without invented questions |
| PRA-02 | Save answers, resume, submit and inspect attempt history | api/attempts.py, api/results.py | Saved response survives refresh. Submission enters evaluation. Another learner cannot open it |
| PRA-03 | Evaluate MCQ, short, descriptive, analytical, comprehension, essay and précis tasks using applicable methods | schemas/questions.py, services/assessment_engine.py, services/writing_practice.py | Show appropriate scoring method, available marks, pending states and feedback per item |
| PRA-04 | Preview a revision using the frozen basis of assessment | services/revision_preview.py, services/learner_view.py | Preview leaves original mark, attempt count and saved evidence unchanged |
| PRA-05 | State the maximum requested practice size and retain active quiz flags on same-tab refresh | frontend features/practice/PracticeSetupPage.tsx, Quiz.tsx, AttemptPage.tsx | A smaller approved pool is explained. A refreshed attempt retains its flags and another attempt does not inherit them. |
| REV-01 | Request answer review and support authorized claim, release, response and appeal workflows | api/student_reviews.py, services/student_reviews.py | Verify role, ownership, revision conflicts and visibility of returned feedback |
| AST-01 | Explain a topic, structure an outline or give draft suggestions with traceable sources | api/assistant.py, schemas/assistant.py, services/retrieval.py, services/assistant.py | Check relevant lead, distinct outline points, supported draft suggestion and refusal with no evidence |
| AST-02 | Allow the learner to select or clear a previous reading for follow-up questions | schemas/assistant.py, services/retrieval.py, frontend features/assistant | The same short question requests clarification without context and returns cited support with a matching reading. No cross-topic or withdrawn evidence. |
| AST-03 | Open a cited passage in the reading and handle changed text | frontend features/assistant/GuidanceResult.tsx, features/materials/MaterialPage.tsx | Only show an exact quote if it occurs in the current body. Provide a warning if unavailable. |
| AST-04 | List currently searchable readings per topic and resolve named catalogue articles through references in approved notes | api/assistant.py, repositories/resources.py, services/retrieval.py | Selecting a reading fills the question field. A dated query cites the matching event. A link alone may open a library record but cannot supply quoted evidence. |
| ANA-01 | Report attempts, scored answers, methods, subject comparisons, time trends and evidence-backed topic indicators | api/analytics.py, services/analytics_metrics.py, frontend features/progress | Filter by time, subject and type. Separate missing, pending, zero and advisory scores |
| ANA-02 | Display meaningful comparisons only and handle sparse histories | services/analytics_metrics.py, frontend features/progress/TrendLine.tsx | A single week has a summary. A gap has no fabricated value. The last two recorded weeks of the same method show a percentage-point change unless a rubric warning applies. |
| REC-01 | Prioritize the next topic, explain evidence and offer a valid reading, practice or revision action | api/learning.py, services/recommendations.py, services/evidence.py | Correct topic opens, insufficient evidence is explicit and saved recommendation records remain accessible |
| ADM-01 | Manage catalogue, material files, paper inventory, question drafts, question versions and rubrics | api/admin_*.py, frontend features/admin | Check publish, review and withdrawal on disposable records. Existing attempts retain their snapshots |
| ADM-02 | Manage user access, review platform analytics and observe service readiness | api/admin_users.py, api/analytics.py, api/health.py | Student cannot access privileged data. Distinguish API health from model and search readiness |

## 5. Algorithms, business rules and limitations

### Evaluation

- Objective work uses key matching or rule checks where supported. Keep private short-answer keys, numeric tolerances, rubric targets and internal diagnostics off student responses.
- Guided writing compares the response to weighted rubric points with local semantic similarity and supporting checks. The estimate is available marks multiplied by supported weight divided by total weight. Unsupported or contradicted points receive no credit. Similarity is not a correctness probability.
- Prompt-only writing uses question relevance, distinct support, reasoning, examples and repetition checks. The estimate is capped at 80%. A single unsupported claim is capped at 25%. Show the weaker evidence basis. Essay and précis checks and reviewer assessment have separate roles.
- A revision preview uses the saved question and rubric basis. Missing models or unusable rubrics must never generate an invented mark. Review [AI-Assessment.md](AI-Assessment.md) and the actual service rules when finalizing thresholds.

### Assistant and retrieval

`POST /api/v1/assistant/guidance` accepts topic_id, query, mode, optional context_resource_id and, for IMPROVE only, draft_text. EXPLAIN is the default. Limit queries to 1,000 characters and drafts to 600 words and 8,000 characters. The service enforces 20 requests per student per hour. Return 422 for invalid input, 429 when limited and 503 MODEL_UNAVAILABLE on model failure. Insufficient evidence returns NO_CONTEXT with no invented citations. A successful result can include a lead, support, cited excerpts, outline sections and draft suggestions.

A catalogue record may list a speech under a different name from the approved note that quotes it. Resolve an exact title or an unambiguous set of title terms within the topic. A complete URL in the note’s closing reference list can establish the link. Require matching passage terms before using this route below the normal similarity threshold. When the learner supplies one full date in English, require the same date in the passage and prioritize the sentence that contains it. Prefer a directly named reading over another reading with similar wording. A catalogue link is presented separately from the cited answer.

Search only readable chunks matching the current published revision and embedding configuration. Videos, papers and PDF-only records do not contribute automatic text. Restrict a contextual search to the selected reading within the topic. Resolve short references with the server-side title. No transcript is sent. Changing topic or clearing the selection removes that context.

Use normalized MiniLM embeddings with a default similarity threshold of 0.45. At the default setting an exact normalized title or multiple verified numbered references can qualify a passage. All specified provisions must occur in the same chunk. During chunk selection within a reading, add 0.09 per shared focus term up to five. Across readings, prioritize an exact title and use similarity plus 0.04 times the query-word overlap fraction with the title. When there are no ordinary matches and no numbered references, the opening chunk can qualify if all focus terms (at least two) occur in both title and introduction and title similarity meets the default threshold. Use intent, section relevance and distinct supporting evidence when choosing excerpts. Ground factual points in the cited reading. These heuristics need evaluation on unseen questions.

### Personal analytics and recommendations

Use the latest evaluation of a completed attempt. Compute each score family as 100 × sum of earned marks / sum of available marks across valid scored rows. Missing marks are excluded. Split objective, reviewer, guided semantic estimates and prompt estimates. Use Pakistan time for weekly boundaries. A blank week has no observation.

Only DESCRIPTIVE, ANALYTICAL and COMPREHENSION accept guided or prompt estimates in analytics. Exclude such estimates on ESSAY and PRECIS, while keeping valid human marks. Show active methods, the number of scored answers, marks and weekly values. Reject reversed date ranges before requesting analytics. Compare subjects only when at least two are present. The next-action card uses overall history independently of the reporting filters.

For topic indicators, use objective and human review evidence separately. Keep up to five recent distinct questions per topic and method group. With normalized scores x and count n, the smoothed score is (1 + sum of x) / (2 + n). Require three distinct items for a label. Below 0.50 needs practice and at least 0.75 is strong. Insufficient evidence uses a neutral ranking input, never a displayed student score. Advisory AI estimates do not establish mastery. Inspect services/evidence.py for the exact grouping and tie handling.

Exclude strong topics from recommendation candidates. A topic without sufficient history gets a neutral internal starting value. Rank resources by 0.6 × need + 0.3 × question-type match + 0.1 × unopened status. Present the reason, an appropriate reading, and practice when approved questions exist. Keep saved recommendation records distinct from live rankings.

### Historical trends

For each topic, F is the share of eligible papers containing it. R is the equivalent share weighted by 1 / (1 + latest year − paper year). The ranking value is 0.7 × F + 0.3 × R. Repeated mentions count once per subject-year. Distinguish this historical measure from learner performance and exam prediction.

## 6. Logical data model

| Group | Main records and relationships |
|---|---|
| Identity | User has sessions, consents and account state. Activity events, bookmarks and private records must be filtered by owner |
| Curriculum | Subjects group topics. Resources carry publication status, revision and topic links. Resource chunks reference the exact resource revision |
| Assessment | Versioned questions and rubrics supply snapshots to attempts. Attempts hold responses. Evaluation revisions hold result items and method-specific marks |
| Review | Requests link learner, attempt and question with reviewer assignment, workflow state and revision checks |
| Personalization | Evidence is read from eligible results. Recommendation snapshots retain the selected action and its basis |
| Editorial and operations | Sources, articles, paper inventory, files, feed jobs, audit events, worker state and deletion records support administration |

For the final logical ER diagram verify field names, optional links, embedded subdocuments, indexes and cardinality in backend/app/repositories, schemas and db.py. Do not translate every repository file into a separate MongoDB collection automatically.

## 7. Interface examples

All paths below follow /api/v1. Confirm any changes in the final integration branch.

| Method and path | Purpose |
|---|---|
| GET /practice/inventory | Available practice inventory |
| POST /attempts and PUT /attempts/{attempt_id}/responses/{question_id} | Start an attempt and save an answer |
| POST /attempts/{attempt_id}/submit | Queue evaluation, HTTP 202 |
| GET /me/attempts and GET /me/analytics | Learner history and performance |
| GET /me/recommendations, /me/recommendations/records and /me/next-action | Study plan, saved records and next step |
| GET /assistant/readings?topic_id=… | Student access to titles and IDs with current, readable text. See AST-04 |
| POST /assistant/guidance | Topic-scoped assistance with optional reading context. See AST-01 to AST-03 |
| GET /topics/trends and GET /lectures | Historical topic analysis and lecture discovery |
| GET /admin/analytics | Administrative reporting |

## 8. Nonfunctional requirements and verification

- **Security and privacy.** Verify session cookie handling, CSRF and origin checks, password hashing, rate limits, role enforcement, record ownership, file integrity, deletion workflow and safe public projections. Test access boundaries with separate disposable users.
- **Reliability.** Verify interrupted practice, repeated submissions, worker unavailability, model failure, stale resource revisions, empty states, restart persistence and backup restoration in isolation. Preserve original marks and historical records.
- **Usability and accessibility.** Keyboard navigation, visible focus, readable labels, text equivalents for chart values, no color-only indicators and usable small-screen controls. Verify both themes and report actual accessibility findings.
- **Performance.** Measure cold start, warmed Assistant response, evaluation latency, dashboard latency and memory with recorded hardware, corpus size, sample count and concurrency. Establish target values with the team. No unmeasured service guarantee belongs in the SRS.
- **Maintainability and provenance.** Trace each requirement to a module, interface and test. Pin dependencies and model versions, retain source and licensing metadata, document migrations and keep private data out of Git.

## 9. Observed coverage and limits

At cf73bb2 the isolated portal exposed 279 unique published materials (116 books, 62 papers, 60 notes, 23 videos, 18 articles), 264 questions in the admin listing and 13 rubrics. The earlier catalogue total counted entries across main and alternative lists, which can refer to the same material. Do not add those totals to the portal count. The syllabus index contains 53 sections. Local checks covered 23 mapped PDFs, three additional papers and one syllabus. External links may require internet access.

The isolated search index contained 51 distinct resources and 101 chunks. The six mock configurations exercised were Essay, English Précis and Composition, General Science and Ability, Current Affairs, Pakistan Affairs and Islamic Studies. Listing a syllabus section does not imply searchable prose or a complete question bank. The OpenAPI inventory showed 78 paths with 91 operations. These counts describe one installation and are not contractual minima.

## 10. End-to-end verification matrix

Run against disposable accounts, files and a dedicated database. Capture actor, precondition, input, expected behavior, actual result, evidence, build SHA and status. Never label an unexecuted case as passing.

| Case | Exercise | Expected observation |
|---|---|---|
| E01 | Start services and log in as each actor | API, worker, model and search states distinguish ready from degraded |
| E02 | Register, sign out, sign in and check another student's records | Sessions expire correctly and private data remains isolated |
| E03 | Search, filter, bookmark, open PDF, syllabus section, lecture and article | Correct resource and provenance, graceful unavailable link handling |
| E04 | Save, refresh, resume and submit objective and written practice | Persistent responses, one submission, correct method and explanation |
| E05 | Compare revision and request review | Original result survives. Authorized reviewer can act. Unauthorized accounts cannot |
| E06 | Test Assistant modes and missing evidence using [the Assistant cases](ASSISTANT-CHECKS.md) | Relevant citations open the claimed source, validation is useful |
| E07 | Inspect Progress on empty, sparse and mixed histories | Reconciled totals, time boundaries, separate methods and honest gaps |
| E08 | Follow Study Next and reopen a recommendation record | Explanation matches evidence and selected topic opens correctly |
| E09 | Check trends, admin editing, content review, withdrawal and search refresh | Historical counts reconcile and withdrawn text stops appearing |
| E10 | Simulate unavailable model or file on isolated setup and recover | Visible degraded status without invented results |
| E11 | Check keyboard, phone, tablet, desktop, both themes and branding | No clipping, hidden controls, outdated product labels or dead navigation |
| E12 | Restart, restore a disposable backup and recheck history | Data retained, no interaction with the learner database |

Frontend checks from frontend are `npm run lint`, `npm run build` and `npm test`. From backend use the prepared Python 3.12 environment with `python -m pytest` after confirming the test-only URI and file locations. Inspect backend/tests/conftest.py first. The fixture drops the test database. Record skips, real-model coverage, browser results and unverified workflows separately.

At cf73bb2 Codex exercised the isolated installation through the browser, API, simulated DOM, database and model. See [the run record](WORK-SINCE-ASTRA.md#5-verification-on-the-isolated-installation). The matrix specifies acceptance coverage. It does not certify every control. Official dump/restore, POSIX permissions, exhaustive keyboard and external service checks, separate Astra review and any combined-repository build remain unverified.

## 11. Preparing the university SRS

Use the university template and final source. Include purpose, scope, definitions, stakeholders, operating environment, dependencies, use cases, preconditions, normal and exception flows, numbered requirements, external interfaces, data dictionary, business rules, quality criteria, traceability, assumptions, exclusions, bibliography and revision history. Draw a system context diagram, role-based use cases, component diagram, logical data diagram and sequence diagrams for practice, Assistant and recommendation generation. Use screenshots from the final running build, anonymized test evidence and verified citations.

Reconcile [the handover](NEXT-ACCOUNT.md), [work report](WORK-SINCE-ASTRA.md), [design decisions](decisions.md), [module notes](modules/), [assessment notes](AI-Assessment.md) and the exact release revision. This reference covers the local application. Record any later repository integration, schema or contract changes and test results before using it for a combined release.
