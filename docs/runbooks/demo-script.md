# Demo script: CSS Compass AI (about 8 minutes)

First rehearsed twice on 27 Dec 2026 with sample content (`docs/evidence/A3/`), then with the loaded content
(`docs/evidence/A3-content/`). On 28 Dec 2026 **all of steps 1 to 16, including 11 to 14**, were run again in real
Chrome on the finished stack of pull requests 75 to 88, with the real content, the real MiniLM model and the news
classifier switched on: `docs/evidence/A3-full-run/`. Every step passed. That was a technical run by an AI, not a
trial with students. **Run the whole script once yourself before showing it.**

## Start it (3 steps)

1. Make sure MongoDB is running: `brew services start mongodb-community` (skip if it already is).
2. In a terminal, from the repository folder:

   ```bash
   bash backend/scripts/demo.sh
   ```

   It resets a **separate throwaway demo database** (`css_compass_a3_demo`, demo-only file storage, never
   `css_compass`), loads the content batches in `backend/storage/content-batches` (ignored by Git, so only on this
   Mac), builds the search index, starts the API, the marking worker with the real model, and the website, and prints
   `Demo ready` after about a minute. `Ctrl+C` in that terminal stops everything. To start again without wiping what you did,
   use `bash backend/scripts/demo.sh --no-reset`.
   The news sorter needs `backend/storage/models/news-classifier.npz` (not in Git; it is on this Mac). Without it the
   news is sorted by keyword rules and nothing else changes.
3. Open <http://localhost:5173> in Chrome. Sign in as **student1@example.test**, password **Passw0rd-Seed-Only**
   (a made-up demo password).

**Before the audience arrives (30 seconds, once after every start):** sign in, open **Assistant**, choose Pakistan
Affairs, Freedom movement, type any question and press Ask. The first question loads the model and takes about 9
seconds; later ones take 1 to 2 seconds. Then sign out and sign in again so the demo starts from a clean page.
Close other heavy programs. Use a window at least 1366 px wide.

## Say this first (30 seconds)

> "This is CSS Compass AI, a study app for the CSS exam. The notes and multiple-choice questions were **drafted with AI
> from the sources they link to**, and approved as a batch for this demo. No subject expert has checked them item by
> item. The written-answer feedback is **not validated yet**:
> we have **no accuracy results**, because real student answers and human marks have not been collected. So the app
> shows **evidence, not a mark**, and says so on screen."

## Part 1. Written-answer feedback (the core AI module, about 3 minutes)

Account: `student1@example.test`.

| # | Click | Say | You should see |
|---|-------|-----|----------------|
| 1 | **Practice** | "A student chooses what to practise. Only approved questions are used." | The set-up page. |
| 2 | Choose **Pakistan Affairs**, tick **Freedom movement**, set **5 questions**, leave **Untimed**, press **Start practice** | "One topic, four questions: two multiple choice, one short answer, one written answer." | Question 1 of 4. The order of the four questions changes every time. |
| 3 | Answer the multiple-choice questions: **Minto Park** for where the League met, **10** for the years between Iqbal's address and the Lahore Resolution. In the short-answer box type **1940**. | "Each answer is saved to the server as the student goes, so a lost connection does not lose work." | "Answered and saved" under each answer. |
| 4 | On the **written** question ("Discuss the significance of the Lahore Resolution"), paste **answer A** (below) | "This is a deliberately thin answer. It says what happened but not why it mattered." | Word counter "0 words of 400" counting up. The line "Feedback only: no automatic mark". |
| 5 | **Review and submit**, then **Submit answers** | "Marking runs in a separate worker so the page never freezes." | "Your answers are being checked", then the result in about 4 seconds. |
| 6 | Scroll to **Question 4 (Concept feedback)**. Point at the green highlighted sentences and the badges. Click **Show in my answer →** on a detected concept. | "The rubric has four key points. The system compares each one **by meaning** with the student's sentences, and shows **the exact sentence** that supports it. Two points are detected. Two say **not detected**, with the words *this does not prove it is absent*." | "2 detected, 0 uncertain, 2 not detected". Under each missing point a link **Study this concept: <note>**, and under "Topics to strengthen" the two missing points with **Open reading** links to the notes that cover them. |
| 7 | Click the tabs **How this was assessed** and **Writing check** | "It shows its version, its model (MiniLM) and its limits. Notice there is **no number and no mark** for the written answer. We withhold it until the checker is validated." | The line "Concept feedback only: no coverage figure is shown until the checker is validated." |

**Answer A (thin, paste it):**

> The Lahore Resolution was passed in 1940 at a session of the Muslim League held at Lahore. It demanded that the
> Muslim-majority areas of India should become independent states. It was an important event in the history of
> Pakistan and Muslims were very happy about it.

Rehearsed result, both runs: 2 detected (the demand for separate states; the 1940 Lahore session), 0 uncertain, 2 not
detected (the shift from safeguards to self-determination; mass support before 1947). The first attempt also gives
**1 of 1** for each multiple-choice question. The short answer (typed as `1940`) is marked automatically.
No total is shown for the whole attempt while a written answer has no mark: "no total yet" is on purpose.

## Part 2. The learning flow (about 3 minutes)

Same account, same browser tab.

| # | Click | Say | You should see |
|---|-------|-----|----------------|
| 8 | **Progress** | "The student sees what they have attempted, by subject, and a next step. Objective marks and AI feedback are kept apart and the AI one is labelled *not a mark*." | "Pakistan Affairs: 4 of 36 questions attempted". "AI coverage index: No data yet". |
| 8b | **Study next** | "The checker also lists the key points it did **not** find in the latest written answer, with the notes that cover them. This is advice, not a mark." | A list **Review these concepts** with two cards: "Explains the shift from safeguards to self-determination" (two notes) and "Links it to mass mobilisation before 1947" (one note), each with a **Review this concept: <note>** link. The topic suggestions above it are unchanged. After step 12 (the fuller answer) the list is empty, because no point is "not detected" any more. |
| 9 | **Study** > **Pakistan Affairs** > **Freedom movement** | "Now the student goes to the library to close the gap. Notes show their sources and the date they were approved." | Nine reading notes (the list also shows four past-paper entries). |
| 10 | Open **The Lahore Resolution of 1940**, press **Save**, then **← Library** and **All bookmarks** | "Every note says where it came from and that it was drafted with AI. Students can save it." | The note, with its source line, "Approved <the day the demo was loaded>" and references at the end, then the note listed under bookmarks. |
| 11 | **Practice** again, same choices (Pakistan Affairs, Freedom movement, 5 questions), **Start practice** | "The student practises the same topic again." | Four questions again, in a new order. |
| 12 | On the written question paste **answer B** (below). Answer the multiple-choice and short questions as before. **Review and submit**, **Submit answers**. | "A fuller answer, which now explains the change of goal and the mass support." | The result in about 4 seconds. |
| 13 | Scroll to the concept feedback | "The two points that were *not detected* are now at least *uncertain*. Uncertain means the checker **cannot decide**, so it does not claim it. We would rather say *unsure* than give a wrong tick." | "2 detected, 2 uncertain, 0 not detected". |
| 14 | **Progress** | "The picture updates." | Objective marks 100% from 6 answers, the question-type chart, "AI coverage index: No data yet" still. |

**Answer B (fuller, paste it):**

> In March 1940 the All-India Muslim League met at Lahore and passed a resolution asking that the Muslim-majority
> areas in the north-west and east of India be grouped into independent states, a separate homeland for Muslims.
> Until then the League had mostly asked for safeguards for Muslims inside a united India, so the resolution changed
> its political goal to self-determination. The demand gave the League a clear programme and, over the next years, it
> won mass support among Muslims, which showed in the 1946 elections and led to Pakistan in 1947.

## Part 3. The learning assistant (M08, about 1 minute)

| # | Click | Say | You should see |
|---|-------|-----|----------------|
| 15 | **Assistant**. Subject **Pakistan Affairs**, topic **Freedom movement**, type **Why was the Lahore Resolution important?**, **Ask** | "The assistant does not write answers. It finds passages in **approved** material that match the question, shows the source and a similarity score, *not a mark*." | "3 approved passages ... matched": the note *The Lahore Resolution of 1940* first, with "Match 0.65". |
| 16 | Replace the question with **What was the GDP of Brazil in 2019?**, **Ask** | "If the notes do not cover it, it says so instead of making something up." | "Insufficient evidence: not enough approved material ... matches your question." |

**Lectures** (optional, needs internet): open **Lectures** and play one, for example *How the Paris Agreement works*
(2 minutes). All 11 played on 27 Dec 2026; on 28 Dec each of the 11 lecture pages was opened and carried its YouTube
player (not played again).

**Past papers** (optional): **Study** > **Past papers** lists 19 entries by subject and year, each with its source.

## Part 4. Newer features (optional, about 2 minutes)

| Click | Say | You should see |
|-------|-----|----------------|
| Student: **Study** > **Pakistan Affairs** > **Economy of Pakistan** > the note **Inflation and household purchasing power** | "A note now lists the lectures for its topic, so a student can watch as well as read." | **Related lectures**: *Pakistan's Economic Crisis: Near Default?* (7 min, PIDE Official), with **Watch on YouTube**. The Freedom movement notes say "No approved lectures here yet": there is none for that topic. |
| Student: **Practice** > **Past-paper writing practice** (only if the 131 questions have been approved, see below) | "These are written from our own summaries of past papers, not the paper's wording. The student writes, the app saves, and says plainly that there is no mark and no AI feedback." | Questions labelled "Based on Pakistan Affairs 2025, Q2" with a link to the original paper. After submit: "Not marked (writing practice)" and only the length and layout checks. |
| Admin (`admin@example.test`): **Subjects, topics and sources** | "Staff can add and rename these. Nothing is deleted, because other content points at them." | The three lists with their add forms; a repeated code is refused ("A subject with the code PA already exists"). |
| Admin: **Past-paper inventory** | "Staff record how many questions each real paper had, or that a paper could not be obtained. The trends page shows this honestly." | Save a paper as "Paper not available" (a reason is required) and it is listed. |

**Past-paper trends** no longer counts the made-up sample questions (D63), so on the demo it says no past-paper questions are
tagged. That is correct: the 19 loaded papers are topic lists, not question records. Do not present it as a feature.

Then **Log out**.

**Writing practice is empty until you approve it.** The 131 questions are in the batch
`backend/storage/content-batches/2026-12-28-writing-practice` with no `approval.json`, so the loader keeps them as
**drafts** and the student page is empty. They were written by an AI and no subject expert checked them. Add an
`approval.json` (who approved them and what was and was not checked, like the other batches) and run `demo.sh` again
to show them. Do not write an approval for someone else.

## If you are asked

- **How accurate is the written feedback?** "We do not know yet. We have no real student answers and no human marks. We
  have a plan to compare MiniLM with simple word overlap on held-out answers marked by two people. Until then the app
  does not show a coverage number."
- **Who checked the content?** "It was drafted with AI from linked sources and approved as one batch for the demo.
  There was no item-by-item review, second reviewer or Islamic Studies expert check. That is the next step before any
  student uses it."
- **Is it a trial with students?** No. These runs were a technical rehearsal; no student has used it.

## Known limits (so they do not surprise you)

- **Some content is still sample text.** The written, short-answer, essay and précis questions, their rubrics and the
  English Essay multiple-choice questions were written by the team for development.
- **Past papers are lists of question topics**, not the papers' wording, and no person has reviewed them. 15 were
  compared with FPSC originals; 4 (Pakistan Affairs 2021, Current Affairs 2021 to 2023) say **third-party copy, not
  confirmed by FPSC** in their source title, each with its own subject and year (after the rename in `demo-setup.md`). Pakistan Affairs 2022 is missing because its FPSC link does not open.
- **Books** has nothing to show.
- **The topic suggestions on "What to study next" do not react to the written gap.** By design (rule M04-R1)
  written-answer coverage is not used for the topic suggestions, only objective marks. After the first attempt (all
  multiple-choice right) it suggests a topic not practised yet. The separate **Review these concepts** list (step 8b) is
  what links a missed point to a note. Do not say "the app recommended this note" about the topic suggestions.
- **Current affairs is empty on a fresh demo.** The news feed is switched off (no permitted feed), so staff add items.
  The trained news sorter only runs on a feed import. Do not open the page, or add 3 to 5 real items by hand first
  (see "Adding current affairs by hand" in `demo-setup.md`); each then shows with its category and "Related subjects".
- **Concept results come from the real model** and are not forced. They were identical in both rehearsals, but if
  yours differ, describe what is on the screen, not what this script says.
- The 131 writing-practice questions and the 15 + 4 past-paper summaries were written by an AI. Four of the 19 past
  papers are labelled "third-party copy, not confirmed by FPSC". Four source entries in the catalogue share the same
  title ("Topic summaries made from a third-party copy..."): rename them by paper in **Subjects, topics and sources**.

## If something goes wrong

| Symptom | Do |
|---------|----|
| "waiting to be marked" for more than a minute | The worker has no model. Stop with Ctrl+C and start `demo.sh` again (it re-installs the model group). A plain `uv sync` removes it. Look at `backend/storage/a3-demo/logs/worker.log`. |
| "You already have an open attempt for this subject" | Press **Find your open attempt** and submit it, or reset with `demo.sh`. |
| Port 8000 or 5173 is in use | Stop the other program, then run `demo.sh` again. |
| Assistant "Searching…" for a long time on the first question | The model is loading, up to about 10 seconds. |
| Everything odd | `Ctrl+C`, then `bash backend/scripts/demo.sh` again. It always starts from a clean state. |

Windows: `demo.sh` is written for macOS. On Windows follow `docs/runbooks/demo-setup.md` by hand.
