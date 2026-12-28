# The Aspirant | Handover for the next account

**29 December 2026 · BS Artificial Intelligence · CSS exam preparation FYP**

Current product name in code is CSS Compass AI. The requested new name is **The Aspirant**. Application baseline for this handover is [1fd586d](https://github.com/moeezzafar000/CSS-Compass-Local/commit/1fd586d0b57f5e1a32b25ea867970416d65a4e54). This is a continuation of an existing project.

## Copy this prompt into the new account

> Continue my existing BS AI FYP on this Windows PC. Read docs/NEXT-ACCOUNT.md, docs/SRS-SOURCE.md and docs/WORK-SINCE-ASTRA.md in moeezzafar000/CSS-Compass-Local first. Work directly in the verified checkout. Keep usage low. Understand the whole system and document its flows, then reproduce and fix remaining Assistant issues and simplify Progress for students. Keep descriptive evaluation, real data, Study Next and citations working. Rebrand the entire product as The Aspirant. Identify both repositories, confirm the original and destination with me, and merge the code safely on an integration branch. Clarify the scope of Claude removal from the original repo and perform the agreed cleanup. Do not rewrite history or delete data. Have Astra run end-to-end checks of the final merged app across roles, fix failures, retest and leave it running. Only then produce a complete evidence-backed report of all work since Astra started and refresh the SRS source. Push tested work to the agreed GitHub destination and give me the verified commit, report paths and running URL. Start independent tasks immediately. Ask only for missing decisions together.

## Where to start on the same PC

In PowerShell, locate the original working tree with the following commands. This uses the signed-in Windows profile so the repository does not need to publish a personal account path.

```powershell
$repo = Join-Path $HOME 'Documents\Codex\2026-12-28\c-users-zafar-iqbal-asj-documents\CSS-Compass-Local'
Set-Location -LiteralPath $repo
git status -sb
git remote -v
git log -6 --oneline --decorate
git branch -avv
```

- Expected remote is [CSS-Compass-Local](https://github.com/moeezzafar000/CSS-Compass-Local), branch `main`. The 29 December `new-chat\Compass` directory is a working copy of this same repository. Do not treat it as the other team's repo. Earlier paths in HANDOFF.md and port numbers in upstream setup notes are historical.
- On this installation use `Start-Compass.cmd` and `Stop-Compass.cmd` from the checkout. Inspect `launcher/start.py` before restarting anything. Normal web app [5189](http://127.0.0.1:5189/login), API 8029 and MongoDB 27129 use the persistent learner database. Check for running services first. Preserve existing attempts, accounts, uploads, indices and model caches.
- An isolated test installation previously used [5191](http://127.0.0.1:5191/progress), API 8031 and MongoDB 27169. Verify availability before use. This is separate from the normal installation. Keep automated tests on a different disposable MongoDB instance. The pytest fixture drops its test database. Never use learner or preview storage as the pytest target.
- On a new machine Git alone does not include MongoDB data, model caches, passwords, uploaded files or PDF binaries. On this PC look in `D:\FYP\Data` for paper files, `D:\FYP\Data.zip` for source data and Downloads for `1767002683737_Syllabus-for-CE-2016-and-onwards.pdf`. Never upload secrets or personal records. Keep local PDFs out of Git.

## Decisions still needed

1. What is the second repository URL or local path, its branch, which repository is the original, and which branch should receive the merge? Only one distinct origin is verified here.
2. Does "remove Claude" mean project instructions and branding, a runtime integration, or a GitHub app or collaborator? Check each separately. There is a CLAUDE.md and a README link. Historical evaluation provenance also names tools. Preserve accurate citations, authorship and experimental records. Do not infer permission to remove access, alter account settings or rewrite commits.
3. Which commit, timestamp or earlier archive marks Astra's first change? Git has no explicit marker. Start the work log now using the provisional baseline and finalize after testing. If Astra is unavailable in the next account, report the actual tester and leave the Astra-specific review outstanding.

## Execution and acceptance checklist

### 1. Understand the whole project

- [ ] Trace public, student, administrator and reviewer-permission flows from `frontend/src/AppRoutes.tsx` and `features/admin/adminRoutes.tsx` through the API, services, repositories, worker and MongoDB. Compare docs/modules, docs/decisions.md and docs/AI-Assessment.md with current code.
- [ ] Produce a short architecture and data-flow map for viva preparation. Distinguish inherited modules, later changes and outstanding work. Read [the SRS reference](SRS-SOURCE.md) for details.

### 2. Assistant

- [ ] Capture subject, topic, mode, actual query, response, citations and expected evidence before editing. Check worker heartbeat, model load, published text, topic assignments, current chunk revisions and ranking. A book URL or PDF in the library does not automatically supply searchable text.
- [ ] Trace `frontend/src/features/assistant`, `backend/app/api/assistant.py`, `services/assistant.py`, `services/retrieval.py` and `schemas/assistant.py` under backend/app. Distinguish missing content, wrong retrieval, weak response selection and display bugs. Preserve source links, privacy, topic boundaries and honest insufficient-evidence responses.
- [ ] Exercise the cases below and new unseen questions from published readings. Compare each lead and outline point with its cited passage. Avoid hard-coding individual answers or lowering thresholds solely to return more text.

| Mode | Input | Check |
|---|---|---|
| Explain | What did the Lahore Resolution demand? | Political proposal and safeguards grounded in the cited reading |
| Explain | What arrangement did the Muslim League seek at Lahore? | Same meaning, no date-only answer |
| Explain | Who moved the Lahore Resolution? | Named mover, with citation |
| Explain | Why was it significant? | Test what context the UI actually supplies. Ask for clarification if ambiguous |
| Explain | What was Sir Syed Ahmad Khan's role in the Aligarh movement? | Relevant explanation and accessible source |
| Explain | How is the unemployment rate calculated? | Correct topic, numerator and denominator if supported |
| Outline | Explain the significance of the Lahore Resolution | Distinct evidence-backed points and usable structure |
| Improve | Draft saying "The Lahore Resolution was adopted in 1957." | Flag the date against the relevant 1940 source and suggest a revision |
| Explain | How do I bake a cake? | No unrelated CSS answer or fabricated citation |

### 3. Progress and usability

- [ ] First observe what a new student, a writing-only student and a returning student can understand. Prioritize current performance, change over time, weakest supported topic and a direct next action. Keep secondary filters and explanations easy to reach. Confirm keyboard access, readable contrast, touch targets and no horizontal scrolling at 390, 768 and 1440 px in both themes.
- [ ] Inspect `frontend/src/features/progress`, `backend/app/services/analytics.py`, `analytics_metrics.py`, `evidence.py` and `repositories/analytics.py`. Check objective 8/10, guided 15/20 and prompt-only 16/20 appear separately as 80%, 75% and 80% in an isolated test. No blended AI mastery figure. Missing marks stay missing. A scored zero stays zero.
- [ ] Test filters, date boundaries in Pakistan time, one attempt with several answers, missing weeks, revised results, revision previews, subject drill-down and Study Next. A preview must never add another attempt. Do not change the grading algorithm for a dashboard issue.

### 4. Integrate and rename

- [ ] Inventory both trees, preserve uncommitted work and record both starting SHAs. Compare ancestry, unique commits, APIs, schemas, data migrations, lockfiles, models and launchers. Use a separate integration branch. If histories diverge without a common ancestor, inspect overlap and agree on the integration method first. Resolve conflicts feature by feature. Never overwrite either checkout, merge live databases or force-push.
- [ ] Perform the agreed Claude cleanup in the verified original repository. Migrate useful setup and ownership notes and repair links. Check the integrated result for reintroduced references.
- [ ] Rename the product to **The Aspirant** across navigation, authentication, page titles, icons with text, accessibility labels, error pages, admin, generated reports, launchers, visible API descriptions, docs and presentation material. Audit old names and dummy, demo and pilot wording. Preserve working aliases, database names, local storage keys, file paths, Git URLs and historical source titles where changing them would lose data or break compatibility. Treat repository renaming as a separate decision.

### 5. Astra end-to-end verification and final report

- [ ] Use the matrix in [SRS-SOURCE.md](SRS-SOURCE.md). Run frontend build, lint and Vitest, backend pytest including real semantic checks where available, then actual browser workflows against a running API, worker and disposable database. Save the environment, exact commands, expected versus actual results, evidence and skips. Recheck regressions after fixes. Do not claim a full pass from focused tests.
- [ ] After all changes and retests, finalize [WORK-SINCE-ASTRA.md](WORK-SINCE-ASTRA.md). Cover both repositories, every changed file, user-visible impact, assessment preservation, merge resolutions, before/after evidence, outstanding limits and final test counts. Confirm pushed SHAs and give the student a working URL and launch procedure. Keep the final document commit separate from the application SHA it describes.
