# The Aspirant
## Functional and nonfunctional requirements for the Software Requirements Specification

**BS Artificial Intelligence â€¢ Version 1.0 â€¢ 29 December 2026**
Application baseline `cf73bb2` â€¢ 13 modules â€¢ 77 functional requirements â€¢ 16 quality requirements â€¢ 14 business rules

The Aspirant helps students preparing for Pakistanâ€™s Central Superior Services examination find study material, practise questions, review feedback and decide what to study next. The application supports formative practice. The Federal Public Service Commission (FPSC) remains the authority for examination content and official results.

This document preserves the identifiers in the project tracker. Each functional entry describes required behavior, a way to observe it and related business rules or test cases. Acceptance criteria specify what to check. They are not test results. Section 3 distinguishes measurable targets from available evidence. Section 5 identifies changes to the original scope that matter for the university SRS.

## 1. Scope, users and interfaces

| Actor | Permitted work | Access boundary |
|---|---|---|
| Visitor | Read public pages, register and sign in | Private study records require a session. |
| Student | Study, save resources, practise, ask questions, revise, seek review and view progress | The service checks ownership of attempts, saved items, reviews and recommendations. |
| Administrator | Curate materials, manage access, review drafts and inspect aggregate activity | General administration does not grant blanket access to private answers. |
| Reviewer | Claim a requested answer, return evidence and respond to an appeal | Requires an administrator account with reviewer capability and a valid request. |
| Background worker | Process submitted attempts and maintain the search index | Operates on stored versions and reports readiness or failure. |

The current mock configurations cover English Essay, English PrÃ©cis and Composition, General Science and Ability, Current Affairs, Pakistan Affairs and Islamic Studies. The library also lists other references. A listed paper or book does not guarantee searchable text, a complete question bank or an official solution.

The React and TypeScript client calls a FastAPI service under `/api/v1`. MongoDB holds accounts, curriculum records, attempts, evaluation revisions, review requests and recommendations. Private files have separate storage. Local sentence embeddings support matching and retrieval. External articles, book links and YouTube playback depend on the relevant provider.

**Example student journey.** A student opens Pakistan Affairs and bookmarks a reading. The student asks the Assistant about a topic, opens a cited passage and begins a mixed practice session. After submission, the student can inspect each evaluation method, preview a revision, request feedback and follow a study recommendation. A question answered twice counts once towards the distinct-question threshold for a topic label.

## 2. Functional requirements

Module numbers follow the existing project. FR-076 and FR-077 were added later and appear with their owning modules. P0 and P1 are the original priority codes. E identifies the reviewer extension. Each behavior in the table is a requirement on the system. FT, IT and UT identify functional, integration and unit test cases in the tracker. The source paths below are relative to the project root unless a section names a common folder.

### M01 Â· Accounts and learning activity

Students need persistent records and a way to control their account. Opening a resource is an activity event. A score requires an eligible assessment.

**Implementation**  `backend/app/api/auth.py`, `backend/app/api/me.py`, `backend/app/services/auth_service.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-001** P0 | **Register account**. Allow a student to register with a unique valid email and password. | Valid account persists. Duplicate or malformed email receives field-level error. | BR-04 Â· FT-01 |
| **FR-002** P0 | **Secure login and logout**. Authenticate valid accounts and terminate a session on logout. | Valid credentials produce a session. Invalid credentials do not authenticate. Logout revokes active access. | BR-03, BR-04 Â· FT-01 |
| **FR-003** P0 | **Maintain profile**. Let an authenticated student view and update profile fields. | Saved fields reappear on reload. Invalid fields are rejected without overwriting records. | BR-03, BR-04, BR-13 Â· FT-01 |
| **FR-004** P0 | **Track compulsory-subject progress**. Show subject progress as distinct questions attempted and resources explicitly opened, each with its available-catalogue denominator. Opening a resource shall not be labelled mastery. | Empty subjects show no available content. Percentages do not imply complete syllabus mastery. | BR-03, BR-04, BR-13 Â· FT-01 |
| **FR-005** P0 | **Record learning activity**. Record attempts, completed results and explicit resource-open events for the signed-in student. | Reloading shows own history. A resource-open event does not count as learned content. | BR-03, BR-04, BR-13 Â· FT-01 |
| **FR-077** P1 | **Delete account data**. Allow a signed-in student to request deletion of their account, sessions, private answers, evaluations and bookmarks. | Deletion requires recent authentication and completes within seven days. Deleted records do not reappear after restore. Retained research data requires separate consent. | BR-03, BR-04, BR-13 Â· FT-22 |

### M02 Â· Study library and bookmarks

Students browse by subject, topic and year. Syllabus navigation opens the relevant section. Local paper links require a valid file and an approved reference.

**Implementation**  `backend/app/api/study.py`, `backend/app/api/bookmarks.py`, `backend/app/services/local_papers.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-006** P0 | **Browse subjects**. Display study material grouped by CSS compulsory subject and topic. | Selecting a subject and topic returns the associated published resources. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |
| **FR-007** P0 | **Browse past papers**. Present past papers by compulsory subject, examination year and topic where tagged. | Subject/year filtering returns only matching paper records. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |
| **FR-008** P0 | **Access resource types**. Display published notes, team-authored reference answers, sample outlines and reviewed article summaries with their authorship labels. | Each supported type opens. No team-authored solution is labelled an official FPSC answer. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |
| **FR-009** P0 | **View book and source references**. Show book title, author, relevant chapters and valid official/public source links when provided. | Metadata and source link are displayed. Absent links are not fabricated. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |
| **FR-010** P0 | **Search and filter library**. Search materials by subject, topic, resource type and year. | Combined filters return matching results and an empty-state message otherwise. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |
| **FR-011** P0 | **Bookmark resources**. Allow signed-in students to add and remove bookmarks for supported resources. | Bookmark toggles persist per user and cannot change another user's bookmarks. | BR-01, BR-02, BR-03 Â· FT-02, FT-03 |

### M03 Â· Practice sessions and mock papers

An attempt freezes the question versions, marking basis and timing rules. A request for five questions may yield three when only three eligible questions exist. The setup screen states this upper bound.

**Implementation**  `backend/app/api/attempts.py`, `backend/app/api/coverage.py`, `backend/app/api/mock_papers.py`, `backend/app/api/results.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-012** P0 | **Attempt MCQs**. Serve published MCQs without exposing keys before attempt closure and shall save selected option IDs. | Correct, incorrect and skipped options persist. Pre-submit API responses contain no key or rationale. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |
| **FR-013** P0 | **Attempt writing tasks**. Accept descriptive, analytical, comprehension, essay, prÃ©cis and constrained short responses. Enforce the stricter of the question limit and the type limit. | Allow up to 600 words for descriptive or analytical work, 3,000 for essays and 500 for prÃ©cis unless a smaller limit applies. Reject an excess on save. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |
| **FR-014** P0 | **Choose practice mode**. Offer topic practice, question-bank sessions and supported mock papers. Display the available pool and applicable section rules. | An undersized pool contains only approved questions. The same tab retains flags across refresh for the active attempt only. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |
| **FR-015** P0 | **Run timed attempts**. Enforce a server deadline and autosave responses at most every 15 seconds while changed and when navigating. | Changing the device clock does not extend time. After expiry the last server-acknowledged answers are frozen and late writes return 409. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |
| **FR-016** P0 | **Show assessment results**. Show each result with the method, earned marks where available and applicable maximum. Distinguish partial and complete totals. | A pending or failed answer stays unmarked. A subtotal names the available denominator and incomplete items. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |
| **FR-017** P0 | **Persist results by dimension**. Persist result dimensions and method/version metadata without changing prior attempt snapshots. | A rubric update leaves the earlier result unchanged. Recalculation creates a new evaluation revision. | BR-03, BR-05, BR-06, BR-07 Â· FT-04, FT-06, FT-17 |

### M04 Â· Recommendations and Study Next

The student receives an explanation and a valid next step. An empty history produces a starting suggestion. Repeat submissions cannot artificially increase the number of distinct questions.

**Implementation**  `backend/app/api/learning.py`, `backend/app/services/evidence.py`, `backend/app/services/recommendations.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-018** P1 | **Consume learner signals**. Derive recommendations from eligible marked attempts and separately display advisory concept gaps. | Objective/human marks drive performance labels. Coverage indices and feedback-only answers never enter examination-score averages. | BR-08, BR-09 Â· FT-07 |
| **FR-019** P1 | **Find weak and strong topics**. Use the latest eligible result for each of up to five distinct questions per topic and method. Apply the smoothing rule in section 4. | Two distinct questions give insufficient evidence. Repeating either one cannot unlock a label. | BR-08, BR-09 Â· FT-07 |
| **FR-020** P1 | **Diagnose question type weakness**. Group performance by subject, topic and assessment type and display the number of eligible distinct questions. | Essay/prÃ©cis activity is visible even without marks. Missing marks do not create a weak label. | BR-08, BR-09 Â· FT-07 |
| **FR-021** P1 | **Suggest learning resources**. Rank up to five published resources using topic need, resource type and previous opening status. | Every recommendation resolves to a published item and includes the formula inputs or a cold start reason. | BR-08, BR-09 Â· FT-07 |
| **FR-022** P1 | **Present personalized plan**. Show a next-step suggestion from recorded topic indicators or the approved syllabus order for a new user. | The student can follow the suggestion to material or practice. No-history advice is labelled a starting suggestion. | BR-08, BR-09 Â· FT-07 |

### M05 Â· Written answer analysis

The system locates evidence for rubric points, checks contradictions and reports uncertainty. A student can preview edits against the same saved question without overwriting an attempt or adding a result to Progress.

**Implementation**  `backend/app/services/semantic_evaluation.py`, `backend/app/services/practice_marks.py`, `backend/app/services/revision_preview.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-023** P0 | **Accept written answers**. Accept a nonempty typed response bound to the signed-in student's attempt and question snapshot. | Wrong owner, unknown question, blank practice submission and over-limit text are rejected. Skipped mock items are recorded separately. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-024** P0 | **Select type-specific rubric**. Load the stored question and its assessment basis. Use the saved rubric for guided scoring and label prompt-only work separately. | Reject attempts to replace the stored type. Missing guided evidence cannot produce a fabricated rubric mark. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-025** P0 | **Preprocess text**. Preserve original text and offsets, normalize whitespace and split text into token-bounded sentence windows. | Negation, punctuation and numbers remain in encoder inputs. Text after the first model window is represented. Original evidence spans remain recoverable. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-026** P0 | **Compute semantic similarity**. Compare each approved concept/alias with answer windows and store the best candidate passage and cosine similarity. | A versioned result identifies each concept and its original answer offsets. Similarity is labelled a signal, not correctness probability. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-027** P0 | **Apply question specific criteria**. Report concept-match statuses and deterministic task checks. Subjective facts, reasoning and style shall remain reviewer criteria. | Every reported check names its rule or evidence. Unsupported criteria receive not assessed, not invented marks. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-028** P0 | **Identify answer gaps**. Report expected concepts not detected by the configured matcher and uncertain matches with supporting references. | Feedback says not detected rather than certainly absent. Contradictory or ambiguous candidates can remain uncertain. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-029** P0 | **Provide score and feedback**. Show formative estimates with a method label and supporting feedback for eligible work. Reserve a separately validated concept-coverage index for the quality gate in NFR-12. | Distinguish guided and prompt-only marks. Keep unavailable scores empty. Previewing revised text leaves the original and attempt count intact. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |
| **FR-030** P0 | **Link improvement resources**. Link each feedback concept to existing published resources or explicitly show that no resource is available. | Unpublishing a resource removes it from new suggestions without altering the historical feedback record. | BR-07, BR-08, BR-14 Â· FT-05, FT-18, FT-24 |

### M06 Â· Past paper trends and draft questions

Students can trace historical frequency to reviewed paper records. An administrator can turn a topic into a draft practice question. Historical frequency cannot predict a future paper.

**Implementation**  `backend/app/api/trends.py`, `backend/app/services/trends.py`, `backend/app/api/admin_question_drafts.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-031** P1 | **Analyze past papers**. Analyze a selected inventory of manually transcribed and reviewed past-paper question records. | Source year, question number, topic tags and inventory completeness are shown. Raw PDF scans are not silently treated as extracted data. | BR-02, BR-10 Â· FT-08, FT-09 |
| **FR-032** P1 | **Extract recurring topics**. Aggregate administrator-reviewed syllabus topic tags and list the underlying source questions. | Repeated questions in one paper count once for paper prevalence. Multi-tagged questions are disclosed. | BR-02, BR-10 Â· FT-08, FT-09 |
| **FR-033** P1 | **Rank topics transparently**. Rank topics using the frequency and recency formula in section 4 and expose its input counts. | A fixed fixture reproduces rankings including ties. A small or incomplete inventory shows a coverage warning. | BR-02, BR-10 Â· FT-08, FT-09 |
| **FR-034** P1 | **Draft practice questions**. Create an editable practice draft from a selected topic, approved template and source references. | An administrator can review the draft. A student cannot open the draft before publication. | BR-02, BR-10 Â· FT-08, FT-09 |
| **FR-035** P1 | **Require admin publication**. Allow an administrator to approve or reject generated drafts before they are visible to students. | Unapproved generated questions are inaccessible in student practice. | BR-02, BR-10 Â· FT-08, FT-09 |

### M07 Â· Current affairs

Administrators curate articles and check attribution. A configured feed may supply candidate metadata. Relevance measures topic overlap and cannot establish factual correctness.

**Implementation**  `backend/app/api/news.py`, `backend/app/api/admin_sources.py`, `backend/app/services/news_feed.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-036** P1 | **Ingest external articles**. Import permitted article metadata from one configured and allowlisted RSS/API source on admin request. | An import fixture and an available real allowed feed are tested. Unavailable live service shows its last successful fetch time. | BR-01, BR-02, BR-11 Â· FT-10 |
| **FR-037** P1 | **Filter duplicate and poor matches**. Deduplicate canonical URLs and flag repeated normalized titles, and hold malformed or low-relevance items. | Exact duplicate imports create one entry. Different publishers are not merged solely because they discuss the same story. | BR-01, BR-02, BR-11 Â· FT-10 |
| **FR-038** P1 | **Score CSS relevance**. Use the configured topic dictionaries and reproducible keyword rules to assign a relevance score. | A reviewer can trace the result to matched terms and a review reason. | BR-01, BR-02, BR-11 Â· FT-10 |
| **FR-039** P1 | **Categorize current affairs**. Suggest a category from the six configured current-affairs categories and let an admin correct it. | Ties and weak matches enter an uncategorized review state. Only reviewed categories appear publicly. | BR-01, BR-02, BR-11 Â· FT-10 |
| **FR-040** P1 | **Show summaries and sources**. Show an original admin-written summary or permitted publisher excerpt with a source link and review date. | No full-article scrape or full-text summary is claimed when only a headline/excerpt was obtained. | BR-01, BR-02, BR-11 Â· FT-10 |

### M08 Â· Study Assistant

Students choose Explain, Outline or Improve. A follow-up can refer to one previous reading. The service checks that the reading still belongs to the topic and is published. Clearing context restores the full topic search.

**Implementation**  `backend/app/api/assistant.py`, `backend/app/schemas/assistant.py`, `backend/app/services/retrieval.py`, `backend/app/services/assistant.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-041** P1 | **Accept CSS questions**. Accept a selected supported topic and a query of at most 1,000 characters. | Invalid topic or over-limit query returns 422. No relevant context produces an insufficient-evidence response. | BR-02, BR-12, BR-14 Â· FT-11, FT-23 |
| **FR-042** P1 | **Explain concepts**. Explain a concept with a relevant lead and supporting excerpts from current published readings. | Every cited statement resolves to its reading. If the text has changed, the reading view must flag a missing quote. | BR-02, BR-12, BR-14 Â· FT-11, FT-23 |
| **FR-043** P1 | **Suggest answer outlines**. Organize distinct retrieved points into a subject-appropriate outline with citations and writing guidance. | Each evidence point appears in its source. Missing sections must not acquire invented facts. | BR-02, BR-12, BR-14 Â· FT-11, FT-23 |
| **FR-044** P1 | **Improve answer structure**. Accept a draft in Improve mode and suggest structural or evidence-based changes without editing the saved answer. | Reject a missing draft, more than 600 words or more than 8,000 characters. The student can inspect the reading behind a suggested correction. | BR-02, BR-12, BR-14 Â· FT-11, FT-23 |
| **FR-045** P1 | **Recommend context material**. List searchable titles for the topic. Retrieve up to five relevant published sources and support a follow-up restricted to one selected reading. Match library titles to notes through their references. | An unsupported question returns NO_CONTEXT without a citation. A stale or cross-topic selection cannot provide evidence. Clearing the selection restores topic search. | BR-02, BR-12, BR-14 Â· FT-11, FT-23 |

### M09 Â· Assessment routing and scoring

The stored question type controls the marking method. The results page distinguishes exact scoring, advisory writing estimates, unmarked work and failures. A response awaiting evaluation has no numeric mark.

**Implementation**  `backend/app/services/assessment_rules.py`, `backend/app/services/assessment_engine.py`, `backend/app/services/writing_rules.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-046** P0 | **Identify assessment type**. Require an admin-selected assessment type enum for every published question. | No ML question type classifier is required. Unsupported types and type/rubric mismatches block publication. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-047** P0 | **Route evaluation**. Route by stored type and assessment mode to key grading, semantic feedback or reviewer workflow. | A mixed fixture exercises every path. Mode is visible before the learner starts. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-048** P0 | **Grade MCQ keys**. Award full configured MCQ marks for the approved correct option and zero for incorrect or skipped options. | All key fixtures match exactly. Negative marking is disabled in the pilot and its policy is displayed. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-049** P0 | **Check short rules**. Grade only constrained short-answer exercises with approved accepted variants or numeric tolerance rules. | Normalization preserves meaningful negation. Unmatched free-text grammar/idiom answers are sent for review, not assumed incorrect. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-050** P0 | **Invoke semantic rubric evaluator**. Use guided semantic assessment for eligible descriptive, analytical and comprehension responses. Distinguish prompt-only practice where applicable. | The displayed method matches the saved basis. Unavailable feedback cannot turn into an invented mark. No validated concept index is claimed. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-051** P0 | **Use essay/prÃ©cis rubrics**. Apply distinct essay and prÃ©cis checks and support human review for eligible writing. | Show applicable checks separately. An essay or prÃ©cis cannot add a guided or prompt score to analytics. Numeric human rubric scoring remains an extension. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |
| **FR-052** P0 | **Score multiple question mock papers**. Report question-level mock outcomes and aggregate only marks on the same declared paper scale. | Any pending writing mark suppresses the overall total. Provisional scored subtotal states its denominator. Coverage indices are never added to paper marks. | BR-05, BR-06, BR-07, BR-08 Â· FT-06, FT-17, FT-20 |

### M10 Â· Administration and answer review

Administrators control publication and account state. Reviewers handle individual requests through a separate workflow. A reviewer must include a criterion, a quote from the answer, feedback and a next step.

**Implementation**  `backend/app/api/admin_review.py`, `backend/app/api/admin_users.py`, `backend/app/api/admin_materials.py`, `backend/app/api/student_reviews.py`, `backend/app/services/student_reviews.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-053** P0 | **Curate learning materials**. Allow admins to add, edit, unpublish and delete material records. | Only admin role can change resources. Published listing reflects latest status. | BR-01, BR-02, BR-03, BR-10 Â· FT-12, FT-13 |
| **FR-054** P0 | **Upload reference files**. Accept admin PDF files up to 10 MiB, validate extension/signature and store them outside the executable web directory. | Non-PDF, oversized and path-traversal filenames are rejected. Access uses generated IDs, never client filesystem paths. | BR-01, BR-02, BR-03, BR-10 Â· FT-12, FT-13 |
| **FR-055** P0 | **Maintain questions and rubrics**. Version questions, keys, rubric concepts, aliases, anchors and source references before approval. | Publishing validates type, references and mark sums. Editing published content creates a new version. | BR-01, BR-02, BR-05, BR-07 Â· FT-12, FT-13 |
| **FR-056** P1 | **Manage student accounts**. Let admins deactivate accounts and revoke their sessions without changing historical marks. | A previously issued cookie fails immediately after deactivation. A student cannot elevate their role. | BR-01, BR-02, BR-03, BR-10 Â· FT-12, FT-13 |
| **FR-057** P1 | **Review generated questions**. Allow administrators to edit, approve or reject draft questions while retaining origin and version information. | Rejected items remain hidden. The review history identifies the action and version. | BR-01, BR-02, BR-05 Â· FT-12, FT-13 |
| **FR-058** P1 | **View management analytics**. Provide aggregate platform activity and resource utilization summaries to admins. | Admin dashboard renders counts from persisted records without revealing credentials. | BR-01, BR-02, BR-03, BR-10 Â· FT-12, FT-13 |
| **FR-076** E | **Review written answers**. Allow the student to request review, an authorized reviewer to claim and release qualitative feedback, and the owner to appeal with a reason and optional revision. | Reject stale revisions and unauthorized claims. A released response contains evidence and a next step. Appealing preserves the original evaluation and marks. | BR-03, BR-07, BR-08 Â· FT-21 |

### M11 Â· Storage, provenance and history

A resource revision identifies the text that can be cited. An attempt retains its assessment basis even after an editor updates the question. Recommendation snapshots preserve earlier reasons.

**Implementation**  `backend/app/repositories/`, `backend/app/schemas/`, `backend/app/services/learner_view.py`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-059** P0 | **Store user performance**. Persist accounts and immutable scored attempt history and derive progress from eligible results. | After restart the same results and progress appear. Derived summaries can be rebuilt without duplicate counting. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-060** P0 | **Store resource metadata**. Store resource title, subject/topic tags, type, year, authorship, source and publication metadata. | A resource cannot publish without its required source/review fields. File keys contain no credentials. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-061** P0 | **Separate file storage**. Store large document files outside the main database and keep storage references in metadata. | Uploaded file retrieves from configured storage. No PDF binary is stored in metadata documents. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-062** P0 | **Store book references**. Store book title, author, chapter details and available source link. | Book record can be retrieved by subject/topic without fabricating missing fields. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-063** P0 | **Store assessment and rubrics**. Retain immutable published question and rubric versions while referenced by retained attempts. | A later content edit cannot change the key, prompt or rubric of an existing attempt. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-064** P0 | **Store feedback and recommendations**. Store feedback, evidence offsets, method/version IDs and recommendation reasons. | Reopening an attempt reconstructs its original explanation. An evidence offset must be within the saved answer bounds. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |
| **FR-065** P1 | **Store news provenance**. Persist filtered article metadata, category, source URL, summary and review status. | Source and review state remain traceable for every displayed article. | BR-03, BR-07, BR-13 Â· FT-14, FT-19 |

### M12 Â· Progress dashboard

Students can filter by subject, question type and time. A reversed date range must prompt correction. Clearing filters restores history. The overall next action is independent of the active report filter.

**Implementation**  `backend/app/api/analytics.py`, `backend/app/services/analytics_metrics.py`, `frontend/src/features/progress/`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-066** P1 | **Show subject performance**. Report objective, reviewer, guided and prompt-only results separately whenever valid observations exist. | For objective 2/2 and guided 5/20, show 100% and 25% with their separate counts and denominators. | BR-08, BR-09 Â· FT-15 |
| **FR-067** P1 | **Visualize weak topics**. Display topic need labels only when the sample rule in FR-019 is satisfied. | Known fixtures reproduce labels. Uncertainty and insufficient-data states are visually distinct. | BR-08, BR-09 Â· FT-15 |
| **FR-068** P1 | **Break down question types**. Separate results and activity by question type and evaluation mode. | Essay/prÃ©cis submissions awaiting review appear as activity, not zero scores. | BR-08, BR-09 Â· FT-15 |
| **FR-069** P1 | **Trend progress over time**. Display weekly history for each method with readable dates and rubric-change warnings. | A single week shows its values. Missing weeks remain gaps. Suppress the change comparison when either recorded week has a rubric warning. | BR-08, BR-09 Â· FT-15 |
| **FR-070** P1 | **Show actionable insights**. Show the next recommended action and the data supporting it. | Every insight links to an existing practice/resource or an explicit no-resource state. | BR-08, BR-09 Â· FT-15 |

### M13 Â· Video lectures

Approved lecture links share topic tags with notes and practice questions. Students can navigate to related learning material and play a video through its original provider.

**Implementation**  `backend/app/api/lectures.py`, `frontend/src/features/lectures/`

| ID and priority | Required behavior | Acceptance check | Trace |
|---|---|---|---|
| **FR-071** P1 | **Add lecture links**. Let admins enter public YouTube lecture URLs and metadata manually. | Valid link and title create a draft resource. Malformed URLs are rejected. | BR-01, BR-02 Â· FT-16 |
| **FR-072** P1 | **Organize lectures**. Associate lectures with CSS compulsory subjects and topics. | Selecting a subject/topic shows matching approved lectures. | BR-01, BR-02 Â· FT-16 |
| **FR-073** P1 | **Maintain lecture links**. Allow admins to update, remove or unpublish unavailable/irrelevant links. | Unpublished links no longer appear to students. | BR-01, BR-02 Â· FT-16 |
| **FR-074** P1 | **Show topic lectures**. Show published lecture recommendations on relevant topic pages. | Each displayed lecture opens the original YouTube URL. | BR-01, BR-02 Â· FT-16 |
| **FR-075** P1 | **Combine lectures with learning flow**. Display related video links with approved notes and practice using shared subject/topic tags. | No YouTube download, transcript extraction or recommendation API is required. | BR-01, BR-02 Â· FT-16 |

## 3. Nonfunctional requirements

A percentile describes the proportion of observations at or below a value. For example, a two-second p95 target allows at most about 5% of observations above two seconds. Test timings must identify the machine, dataset, concurrency and failure count. Earlier measurements below come from the tracker and describe its test environment. The later Windows preview used a different dataset and configuration.

### Performance and access

**NFR-01 Â· Search latency**

The system shall return paginated material lists and search results within the stated response-time target under the defined concurrent load.

- **Acceptance**  p95 â‰¤2 s over 500 requests with 10 concurrent clients. Record failures and query mix.
- **Verification**  Load-test list and search routes.
- **Evidence**  Prior synthetic run on an Apple M1 with MongoDB 6 recorded p95 of 0.021 s and zero failures. Repeat on the target installation.

**NFR-02 Â· Objective grading latency**

The system shall complete exact key-based grading of a submitted 30-MCQ attempt within the stated latency target.

- **Acceptance**  p95 â‰¤3 s for 30 MCQs, 10 concurrent clients, 50 submissions. Exact grading required.
- **Verification**  Submit fixed MCQ fixtures under concurrent load.
- **Evidence**  Prior synthetic run recorded 1.717 s p95 to completion. Exactness requires separate key comparisons.

**NFR-03 Â· Written feedback latency**

The system shall acknowledge writing submissions promptly, expose queue/retry status and complete supported local feedback within the measured compute budget.

- **Acceptance**  Acknowledgement p95 â‰¤2 s. With one worker and 50 answers of at most 600 words, local compute p90 â‰¤30 s. Report queue time separately and show any retry or failure.
- **Verification**  Timestamp submission, queue start and inference finish.
- **Evidence**  Prior single-worker synthetic run met its targets. Queue delay and inference time need separate reporting on Windows.

**NFR-04 Â· Authorization and ownership**

The system shall enforce authentication, role and record ownership on every protected route and prevent disclosure of another learner's private records.

- **Acceptance**  All protected routes pass anonymous, wrong-owner, student/admin and revoked-session test cases. Zero private-record disclosure in the suite.
- **Verification**  Execute a route-by-role-and-owner matrix.
- **Evidence**  The earlier access matrix and later role and ownership tests support this requirement. Recheck every new route.

### Identity and usability

**NFR-05 Â· Credentials and revocation**

The system shall hash passwords with salted Argon2id, store only hashed session tokens and revoke protected access immediately after logout or deactivation.

- **Acceptance**  All test users use salted Argon2id hashes. No raw tokens stored in session DB. Logout/deactivation denies the next protected request.
- **Verification**  Inspect seeded credentials and exercise revocation.
- **Evidence**  The tracker reports salted hashes, token digests and immediate revocation. Check both logout and administrator deactivation.

**NFR-06 Â· Responsive layout**

The system shall keep core learning and administration controls readable and operable at the specified desktop, tablet and mobile viewport widths.

- **Acceptance**  Core workflows usable at 360, 768 and 1366 CSS px. No clipped buttons or horizontal page scrolling.
- **Verification**  Check each core path at all three viewport widths.
- **Evidence**  Later spot checks covered 390, 768 and 1440 px. Repeat the exact acceptance widths on the current release.

**NFR-07 Â· Accessibility and usability**

The system shall support keyboard completion of core workflows, the specified text contrast and successful unassisted task completion in usability trials.

- **Acceptance**  Keyboard completes sign in, search, attempt and result paths. Text contrast target 4.5:1. At least 4 of 5 walkthrough users complete each core task without intervention.
- **Verification**  Keyboard walkthrough, contrast measurement and task observation.
- **Evidence**  Earlier keyboard checks cover core paths. A complete contrast review and the five-person study remain open.

### Reliability and recovery

**NFR-08 Â· Crash recovery**

The system shall preserve all acknowledged saves after process failure and recover expired work leases without duplicate final evaluations.

- **Acceptance**  Crash tests retain all acknowledged saves. An expired worker lease becomes retryable within 135 s. No duplicate final evaluation revision.
- **Verification**  Kill worker/API at known boundaries and inspect revisions.
- **Evidence**  Save and reload behavior has been exercised. A complete timed crash and lease test remains open on this build.

**NFR-09 Â· Backup and restore**

The system shall back up the database, private files and deletion ledger and restore them within the stated recovery-point and recovery-time limits.

- **Acceptance**  Daily snapshot during demo operation. Recovery point â‰¤24 h and restore rehearsal â‰¤4 h. Include files and deletion ledger.
- **Verification**  Restore database, files and deletion ledger on a clean host.
- **Evidence**  The preview restored a separate QA copy. The official Windows restore rehearsal needs MongoDB Database Tools.

**NFR-10 Â· External service resilience**

The system shall bound external requests, preserve available content and expose last-success/error states when a feed or optional provider fails.

- **Acceptance**  Feed/provider request timeout â‰¤10 s. Cached/retrieved fallback and last-success/error state appear without a blank screen.
- **Verification**  Inject timeouts and provider failures.
- **Evidence**  Earlier stalled-provider tests exist. Live feed availability and permission remain external dependencies.

### Reproducibility and model evaluation

**NFR-11 Â· Reproducible installation**

The system shall support reproducible setup from a clean repository clone with dependency/model locks and passing critical scoring, state and ownership tests.

- **Acceptance**  A fresh clone runs from documented steps on one team machine. All critical scoring, state and ownership tests pass. Dependency/model locks recorded.
- **Verification**  Follow README from a fresh clone and run critical checks.
- **Evidence**  The Windows preview used prepared dependencies. Repeat installation from the published commit on a clean machine.

**NFR-12 Â· Semantic quality gate**

The system shall enable a numeric semantic index only when the frozen held out evaluation satisfies the specified precision, recall and eligible-answer coverage gates.

- **Acceptance**  Evaluate at least 72 held-out answers. Require concept precision â‰¥0.80, recall â‰¥0.60 and eligible-answer coverage â‰¥0.60 before enabling a validated numeric index.
- **Verification**  Freeze the model and thresholds before comparing predictions with independent human labels.
- **Evidence**  Pending independently labelled, consented answers. Existing formative practice marks do not demonstrate these metrics.

**NFR-13 Â· News relevance validation**

The system shall record news-filter quality on a chronological held out set and retain human publication review when the stated quality targets are unmet.

- **Acceptance**  Label at least 100 later items kept separate from tuning. Report class counts, precision, recall and F1. Target precision â‰¥0.80 and recall â‰¥0.60. Retain manual review if either fails.
- **Verification**  Label the chronological held out feed set and compute metrics.
- **Evidence**  Pending a chronological labelled set. Retain manual publication review.

### Privacy and transparency

**NFR-14 Â· Log privacy**

The system shall exclude passwords, API keys, raw session tokens and complete answer text from routine application and access logs.

- **Acceptance**  Zero passwords, API keys, raw session tokens or full answer bodies in routine logs. Verify with seeded secrets and log inspection.
- **Verification**  Seed known test secrets. Inspect application and access logs.
- **Evidence**  The earlier seeded audit found no test secrets in routine logs. Repeat after logging changes.

**NFR-15 Â· Feedback clarity**

The system shall label machine-feedback results as formative, display method/source versions and distinguish coverage indicators from examination marks.

- **Acceptance**  Every machine-feedback path shows formative status and source versions. At least 4 of 5 walkthrough users correctly distinguish coverage from exam marks.
- **Verification**  Ask five users to explain displayed feedback and scoring.
- **Evidence**  Method separation was demonstrated. Student comprehension still requires a five-person trial.

**NFR-16 Â· Transport and erasure**

The system shall protect authenticated remote traffic with HTTPS and delete confirmed private-account data within policy, including replay after backup restoration.

- **Acceptance**  Authenticated remote deployment uses HTTPS. Confirmed deletion removes live private records within seven days and restore replay preserves deletion.
- **Verification**  Inspect HTTPS deployment and execute deletion/restore test.
- **Evidence**  Earlier deletion tests exist. A loopback preview cannot demonstrate remote HTTPS or a complete production restore policy.

## 4. Business rules and calculations

The rules below apply across modules. They explain why two screens can report different quantities for the same attempt.

| ID | Rule |
|---|---|
| BR-01 | Every published resource records source/author, permission basis, checked date and syllabus/topic mapping. Official status applies only to the actual official source, not a derivative solution. |
| BR-02 | Draft resources, questions, news and video links are hidden from student APIs until approved. Unpublish is reversible. Historical references are retained. |
| BR-03 | Students access only their own private records. Admin role is assigned out of band. Reviewer answer access requires a review request and is audited. |
| BR-04 | Normalized email is unique. Passwords are hashed. Session tokens are server-revocable. Deactivation revokes all sessions. |
| BR-05 | A new attempt uses published immutable question/key/rubric versions and a declared assessment mode. |
| BR-06 | Server time governs deadlines. One atomic transition freezes saved answers. Repeated submit cannot add duplicate marks. |
| BR-07 | All scores record origin, method and versions. Criterion marks stay within maximum. Feedback-only or failed items have null marks, never implicit zero. |
| BR-08 | Coverage indices are advisory, never official exam grades. Objective, reviewer and machine advisory results remain separate. Full mock totals require complete marks. |
| BR-09 | Topic labels require three distinct scored questions. Repeat attempts on the same question do not increase the evidence count. No history produces a generic starting path. |
| BR-10 | Topic statistics describe only the recorded past-paper inventory. Generated questions are practice drafts, not predicted examination questions. |
| BR-11 | News requires a source URL, attribution, timestamps and review. Metadata relevance and source reputation do not prove factual accuracy. |
| BR-12 | The Assistant may use approved readings and bounded outline templates. Retrieved text cannot grant access or change permissions. |
| BR-13 | Private data is deleted within seven days of confirmed request. Rotating backups expire within 30 days. Research reuse requires separate consent. |
| BR-14 | A validated numeric concept index requires the approved model, support set and NFR-12 evidence. Advisory practice estimates must be identified separately. |

### How the calculations work

- **Guided practice.** Multiply the maximum mark by the supported rubric weight divided by total rubric weight. A 20-mark response supporting one quarter of the available weight receives a formative 5/20. Contradictory or unsupported points cannot earn credit. Similarity helps locate evidence and cannot prove factual correctness.
- **Prompt-only practice.** When this mode applies, use relevance, distinct support, reasoning, examples and repetition checks. The estimate is capped at 80% of available marks, or 25% for one unsupported claim. Essay and prÃ©cis tasks follow their own checks.
- **Progress.** For each method, take the latest valid evaluation of each completed attempt. Divide total earned marks by total available marks and multiply by 100. A missing mark is excluded. An earned zero is counted. Use Pakistan time for weekly boundaries.
- **Topic indicators.** Normalize each score to a fraction. Use the most recent eligible answer for up to five distinct questions per topic and method. Compute (1 + sum of fractions) / (2 + count). With three or more questions, a result below 0.50 indicates a need for practice and a result of 0.75 or above indicates strength. A generic starting suggestion requires no score.
- **Study Next.** Rank eligible material by 0.6 Ã— topic need + 0.3 Ã— type match + 0.1 Ã— unopened status. Exclude strong topics from the candidate set. Only objective and reviewer evidence contributes to mastery labels.
- **Historical trends.** Combine 70% of the share of papers mentioning a topic with 30% of the recency-weighted share. A paperâ€™s weight is 1 / (1 + latest year âˆ’ paper year). Count a topic once per subject and year.
- **Retrieval.** The local MiniLM model maps text to 384-dimensional vectors. Search eligible chunks from the current published revision. The default similarity threshold is 0.45. Exact titles and verified numbered references have explicit matching rules. For comparisons, require the cited provisions together. Rank eligible evidence by matching terms, section and intent. A publication link can identify an approved note that cites it. A full date in the question must match the passage when there is one specified date. A missing match returns NO_CONTEXT and can still offer a library link separately. A missing model returns a service error. Neither supplies an invented citation.

## 5. Scope decisions for the university SRS

| Related IDs | What the current application supports | What still requires evidence or implementation |
|---|---|---|
| FR-029, FR-050, NFR-12 | Guided and prompt-only estimates for eligible writing. Students can compare a revised answer without overwriting the original. | The earlier tracker describes a separately validated concept index. No qualifying held-out evaluation is documented. Do not report examiner-level accuracy. |
| FR-036, NFR-13 | Configured import, duplicate filtering, relevance and editorial review. | Confirm a permitted live feed and evaluate the required labelled set. |
| FR-041 to FR-045 | Cited extracts, structured outlines and suggestions. A reading ID provides optional context. The service permits 20 requests per student per hour. | No unrestricted conversational memory, live web research or automatic reading of all PDFs. The current index has gaps, including the tested ijma question. |
| FR-051, FR-076 | A student can request qualitative review and appeal. The reviewer quotes evidence and proposes a next step. | The original numeric criterion-mark workflow would require an additional scoring interface and evaluation revision. Releasing comments currently preserves marks. |
| NFR-06 to NFR-09, NFR-15 and NFR-16 | Browser samples, save recovery and a QA data restoration exercise provide partial evidence. | Complete the exact layout matrix, five-user trials, official restore rehearsal and remote deployment checks. |

### Acceptance scenarios for the demonstration

| Scenario | Exercise | Expected observation |
|---|---|---|
| New account | Register, sign in and view Progress before attempting anything. | Show an empty history and a starting suggestion without an invented percentage. |
| Mixed practice | Complete two one-mark objective questions correctly and inspect a guided answer marked 5/20. | One attempt, three answers, 100% objective and 25% guided. A revision preview leaves those counts unchanged. |
| Evidence and context | Ask what the Lahore Resolution demanded. Select its reading, then ask why it was significant. Clear context and repeat the ambiguous question. | The contextual response cites the chosen reading. Without enough context the service requests clarification. |
| Recovery | On an isolated installation, make the model unavailable and retry after it is ready. | Show MODEL_UNAVAILABLE during the outage. An eligible request can then return cited evidence. |
| Review ownership | Request feedback, claim the request with an eligible reviewer and attempt a conflicting release. | Reject the stale update. The owner can view released feedback and appeal. Another student cannot read it. |
| Incomplete mock | Submit a mock containing an unmarked writing item. | Identify any marked subtotal and remaining unmarked work. Leave the full paper result incomplete. |

### Source and evidence record

The original requirement IDs, priorities, rule references and test identifiers come from [the project tracker](CSS-Compass-Tracker.csv). Confirmed changes use [the SRS technical reference](SRS-SOURCE.md), [assessment rules](AI-Assessment.md), the source paths under each module and the [application verification report](WORK-SINCE-ASTRA.md). The [Assistant examples](ASSISTANT-CHECKS.md) record 24 targeted requests. These references support traceability and do not imply that every acceptance criterion has passed.
