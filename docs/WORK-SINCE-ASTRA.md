# The Aspirant | Work since Astra started

**Interim evidence record · 29 December 2026 · through application commit 1fd586d**

This document records verifiable changes in CSS-Compass-Local. It is ready to extend after integration and end-to-end testing. The local history has three application commits at this checkpoint. They share an author and contain no explicit Astra start marker. The initial import is a comparison point, not proof of when Astra began. Earlier work may already be in that import. Verify the boundary against the user's first Astra chat, an earlier archive or the second repository before attributing work to a person or tool.

## Inherited project

[6625b77](https://github.com/moeezzafar000/CSS-Compass-Local/commit/6625b7788904d75fc8e21a8c142b725e02a81120) on 28 December is the first visible commit. Existing functionality included study materials, accounts, practice, reviewer workflows, analytics, retrieval, recommendations and operational tooling. The older [HANDOFF.md](../HANDOFF.md) describes prior UI, privacy, assessment and reviewer changes. Treat those as inherited claims until the earlier baseline is available.

## 29 December · Assessment and student workflow

[c951e8f](https://github.com/moeezzafar000/CSS-Compass-Local/commit/c951e8f68f867303d402b4f5a7845dfa763fb5c6) changed 53 files, adding 510 lines and removing 256.

- Added and refined descriptive practice scoring, answer checks, assessment rules, semantic evaluation, writing limits, practice marks and feedback. Updated attempt snapshots, result projections, mock-paper handling, review and revision comparison.
- Updated student pages for setup, guided and writing practice, quizzes, marking modes, submission, history, results, feedback and revision. Updated home, routing, reading and catalogue presentation.
- Updated startup scripts and assessment documentation. Added regression coverage for scoring, limits, model failure, writing and results. See [AI-Assessment.md](AI-Assessment.md) for the assessment rules and their limitations.

## 29 December · Progress, Study Next, Assistant and library

[1fd586d](https://github.com/moeezzafar000/CSS-Compass-Local/commit/1fd586d0b57f5e1a32b25ea867970416d65a4e54) changed 44 files, adding 1,542 lines and removing 344.

- **Progress.** Scored guided responses and prompt estimates were missing or incomplete in reporting. Added distinct method groups, mark totals, comparisons, weekly trends, filter controls, question-type breakdowns and updated data after result completion. Kept objective and reviewer evidence separate from advisory writing estimates. The grading engine was preserved in this commit.
- **Study Next.** Introduced a prioritized recommendation, explanation, reading and practice actions, filters, saved recommendations and access to revision. Verified that the practice action selected the intended topic.
- **Assistant.** A paraphrase could select a meeting date over the political demand. Questions about the mover or significance could select background material. Revised ranking of eligible content and headings, added specific lead and support citations, improved outline point selection, draft suggestions and recovery when evidence is missing. Verified that a citation opened the published reading. The system still uses local retrieval and structured rules.
- **Library.** Added a searchable 53-section syllabus index with local file links and verified offsets, a separate Comparative Study of Major Religions reading list and papers, and repaired article and type search. Reconciled existing records with supplied sources instead of importing duplicates. Local files remain outside Git.
- **Presentation.** Updated routes, responsive cards, chart containment, headings, controls and links. Checked the main changed screens in light and dark themes at 390, 768 and 1440 pixels.

**Net difference from the first import through 1fd586d** covers 94 distinct paths, 2,049 insertions and 597 deletions. These figures use the endpoint diff because several files changed twice.

## Evidence from the previous application session

| Check | Recorded result | Limitation |
|---|---|---|
| Focused automated tests | 223 backend and 215 frontend tests passed | These were selected suites |
| Frontend quality checks | TypeScript, Vite production build and ESLint passed | Build reported a chunk-size warning |
| Real Assistant requests | Ten cases including two demand phrasings, mover, relevance, date, unrelated request, outline, incorrect draft date, unemployment and Aligarh | No general accuracy percentage or human examiner agreement was established |
| Live practice submission | Two objective answers worth 2/2 and guided writing worth 15/20 appeared separately as 100% and 75%. A preview kept one attempt and three results | Isolated test account only |
| Browser exercise | A separate saved submission displayed 2/2 and 5/20 as 100% and 25%. Followed a recommendation and opened a citation | A full multi-role regression remains pending |
| Resources | All 26 supplied paper files and the syllabus opened through the authenticated local API | External archive links were not exhaustively verified |
| Git | Original checkout and origin/main matched 1fd586d at the application checkpoint | Recheck after integration |

## Final report instructions

After the remaining work in [NEXT-ACCOUNT.md](NEXT-ACCOUNT.md), replace the provisional boundary with verified evidence if available. Record both source branches, the merge base or lack of one, integration resolutions, final application SHA and date. For each task include the original issue, root cause, change, affected files, before/after behavior and test evidence. Distinguish inherited changes from new implementation, including changes already in the other repo. Include the exact final test commands and outcomes, skips, unresolved risks and the final run instructions. Do not count a documentation-only commit as a product feature.

Reproduce the current evidence in the repository root with these commands.

```powershell
git log --reverse --format="%h %as %s"
git diff --shortstat 6625b77 1fd586d
git diff --name-status 6625b77 1fd586d
git show --stat c951e8f
git show --stat 1fd586d
```

## File-level evidence

The following lists are generated from each Git delta. M means modified and A means added. The linked commits above contain every patch.

### c951e8f

```text
A	Start-Compass.cmd
M	Start-Pilot.cmd
A	Stop-Compass.cmd
M	Stop-Pilot.cmd
M	backend/app/schemas/attempts.py
M	backend/app/services/answer_checks.py
M	backend/app/services/assessment_engine.py
M	backend/app/services/assessment_rules.py
M	backend/app/services/assessment_semantic.py
M	backend/app/services/attempt_snapshots.py
M	backend/app/services/attempts.py
M	backend/app/services/learner_view.py
M	backend/app/services/mock_papers.py
A	backend/app/services/practice_marks.py
M	backend/app/services/revision_preview.py
M	backend/app/services/semantic_evaluation.py
M	backend/app/services/student_reviews.py
M	backend/app/services/writing_practice.py
M	backend/app/services/writing_rules.py
M	backend/scripts/catalogue.py
M	backend/scripts/pilot_setup.py
A	backend/scripts/presentation_catalogue.py
M	backend/tests/test_attempts_writing_limits.py
A	backend/tests/test_formative_scoring.py
M	backend/tests/test_results.py
M	backend/tests/test_semantic_feedback.py
M	backend/tests/test_semantic_model_failure.py
M	backend/tests/test_writing_practice.py
M	backend/tests/unit/test_semantic_evaluation.py
M	backend/tests/unit/test_writing_rules.py
A	docs/AI-Assessment.md
M	frontend/src/AppRoutes.tsx
M	frontend/src/api/attempts.ts
M	frontend/src/features/auth/HomePage.tsx
M	frontend/src/features/materials/MaterialPage.tsx
M	frontend/src/features/materials/ResourceList.tsx
M	frontend/src/features/practice/AttemptOutcome.tsx
M	frontend/src/features/practice/AttemptPage.tsx
M	frontend/src/features/practice/HistoryPage.tsx
M	frontend/src/features/practice/MarkingModes.tsx
M	frontend/src/features/practice/PaperScore.tsx
M	frontend/src/features/practice/PilotPage.tsx
M	frontend/src/features/practice/PracticeSetupPage.tsx
M	frontend/src/features/practice/Quiz.tsx
M	frontend/src/features/practice/ResultItems.tsx
M	frontend/src/features/practice/RevisionDesk.tsx
M	frontend/src/features/practice/WritingPracticePage.tsx
M	frontend/src/features/practice/WrittenFeedback.tsx
M	frontend/src/features/practice/markingNote.ts
M	frontend/src/features/practice/mockPaper.test.tsx
M	frontend/src/features/practice/practice.test.tsx
M	frontend/src/features/practice/writingPractice.test.tsx
M	launcher/start.py
```

### 1fd586d

```text
M	backend/app/api/analytics.py
M	backend/app/api/assistant.py
M	backend/app/api/study.py
M	backend/app/repositories/analytics.py
M	backend/app/schemas/analytics.py
M	backend/app/schemas/assistant.py
M	backend/app/schemas/recommendations.py
M	backend/app/services/analytics.py
M	backend/app/services/analytics_metrics.py
M	backend/app/services/assistant.py
M	backend/app/services/local_papers.py
M	backend/app/services/recommendations.py
M	backend/tests/test_analytics_student.py
M	backend/tests/test_assistant.py
A	data/catalogue/reading-files.json
M	frontend/src/AppRoutes.tsx
M	frontend/src/api/analytics.ts
M	frontend/src/api/assistant.ts
M	frontend/src/api/recommendations.ts
M	frontend/src/features/assistant/AssistantPage.tsx
M	frontend/src/features/assistant/GuidanceResult.tsx
M	frontend/src/features/materials/BooksPage.tsx
M	frontend/src/features/materials/LibraryPage.tsx
M	frontend/src/features/materials/PastPapersPage.tsx
M	frontend/src/features/materials/SearchPage.tsx
A	frontend/src/features/materials/SyllabusPage.tsx
A	frontend/src/features/materials/syllabus.json
M	frontend/src/features/practice/AttemptOutcome.tsx
M	frontend/src/features/progress/ChartCard.tsx
A	frontend/src/features/progress/Comparisons.tsx
M	frontend/src/features/progress/MethodCards.tsx
M	frontend/src/features/progress/ProgressPage.tsx
M	frontend/src/features/progress/SubjectProgress.tsx
M	frontend/src/features/progress/TopicBars.tsx
M	frontend/src/features/progress/TrendLine.tsx
M	frontend/src/features/progress/TypeBreakdown.tsx
M	frontend/src/features/progress/analytics.test.tsx
M	frontend/src/features/progress/trendData.ts
M	frontend/src/features/recommendations/ConceptReviews.tsx
M	frontend/src/features/recommendations/RecommendationCard.tsx
M	frontend/src/features/recommendations/RecommendationsPage.tsx
M	frontend/src/features/recommendations/whyText.ts
M	frontend/src/index.css
M	launcher/start.py
```
