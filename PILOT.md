# CSS Compass AI · Windows demonstration

**Air University Islamabad · BS Artificial Intelligence · 28 December 2026**

This is a local academic pilot. The working copy is in `C:\Users\Zafar Iqbal ASJ\Documents\Codex\2026-12-28\new-chat-8\CSS-Compass-Local`. This session could only write to new-chat-8. The original new-chat-6 installation, its learner database and the team repository were left alone. The two copies use different ports. Keep them in different browser profiles because localhost cookies may be shared across ports.

## Start, sign in and stop

In VS Code choose File → Open Folder and select the exact path above. Run these commands in a PowerShell terminal.

```powershell
Set-Location -LiteralPath 'C:\Users\Zafar Iqbal ASJ\Documents\Codex\2026-12-28\new-chat-8\CSS-Compass-Local'
.\Start-Pilot.cmd
```

Leave that terminal open. In another terminal in the same folder run `.\Logins.cmd`. Open [the login page](http://127.0.0.1:5189/login) in a clean profile. Use student@example.test and reviewer@example.test in separate profiles or regular and private windows. The two generated passwords stay in backend/storage/pilot-accounts.txt. Never put this file on a slide or in a source package. Sign out before switching roles.

The launcher starts the included local MongoDB on 27129, FastAPI on 8029, the assessment worker and Vite on 5189. The database name is css_compass_fyp_local. No system MongoDB service is required. Use [live check](http://127.0.0.1:5189/api/v1/health/live) for the API. Wait for the worker and index in Administration before testing writing and search. Read runtime/worker.log if search is still warming up. Service availability alone does not establish model readiness.

Run `.\Stop-Pilot.cmd` and wait for the first terminal to report that it stopped before starting again. Never delete runtime/db or backend/storage to repair a startup error. If the page will not load, inspect runtime/startup.log, api.log, web.log, worker.log and mongo.log. Check for conflicts on the three ports. Do not stop unrelated services.

## Rebuild prerequisites on another computer

This machine already has the local dependencies. For an authorized clean transfer, install Node 22 as declared in frontend/package.json, Python 3.12 and uv. The tested machine used Node 26.15.1 and Python 3.12.16. In frontend run `npm ci`. In backend run `uv sync --frozen --group semantic`. With network access cache the pinned model once from backend.

```powershell
.\.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; from app.ai.encoder import MODEL_ID, MODEL_REVISION; SentenceTransformer(MODEL_ID,revision=MODEL_REVISION,device='cpu')"
```

Use the official MongoDB Community executable as runtime/mongod.exe. The launcher uses local model files in offline mode. The database, executable, environment files, credentials, dependencies, logs, student records, model weights and PDFs are machine-local and excluded from source transfers. The tracked launcher lives in launcher/start.py. Keep the PowerShell and CMD entry points together. Never enable generation or send drafts to an outside service by default.

## Five-minute viva

| Time | Action and claim to demonstrate |
|---|---|
| 0:00–0:35 | Sign in as a student. Filter Past papers by Pakistan Affairs and year. Open a paper and return. Distinguish the source link from an available local file and a topic mapping. |
| 0:35–1:10 | Take a short MCQ exercise. Choose an answer, submit and open the explanation. Show where the result enters progress. Open a rehearsal preview and explain the choice limits. |
| 1:10–2:25 | In guided writing, choose the Jinnah and Lahore question. Submit the two sentences below. Point out the quotation, revision advice, link to the note and absence of a numeric AI mark. Open a second attempt with 1940. Compare the specific date warning. |
| 2:25–3:15 | Request a human review. In the other browser open Answer reviews and release feedback. Return as student and show the revision and appeal controls. The original answer is retained. |
| 3:15–4:15 | Choose Pakistan Affairs → Freedom movement in the assistant. Ask “What did the Lahore Resolution of 1940 demand?” Follow the citation, then ask an unrelated baking question to demonstrate abstention. Show Outline and Improve for the selected topic. |
| 4:15–5:00 | Return to Progress and Recommendations. Explain exactly which submitted evidence changed, which suggestions are cold-start defaults, and why an unmarked answer cannot lower a numeric average. |

**Synthetic test answer** — The Muslim League adopted the Lahore Resolution in March 1957. The demand reflected concerns about permanent minority status and the limits of constitutional safeguards.

## What is different from asking ChatGPT?

The contribution is a testable assessment and learning workflow. Each attempt fixes a question and rubric version. A local model finds related evidence in the learner's own sentences. Explicit checks can challenge a fact even when its wording matches a reference. Published readings are linked to a particular topic. A reviewer can inspect a disputed answer and release a decision while the student retains the original. Scored attempts inform future practice and the student can reopen earlier recommendations. A standalone conversation does not automatically have this institution's versioned evidence, access controls or review history. A configured general model could support a similar system. We make no claim of superior accuracy.

**Explain the AI honestly.** The project uses a frozen sentence-transformers/all-MiniLM-L6-v2 encoder on CPU, revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. spaCy helps split prose into sentences and windows. L2-normalised vectors are compared by dot product, equivalent to cosine similarity. The provisional low and high cutoffs are 0.35 and 0.60. Similarity measures relatedness. Narrow checks for contradictions, dates and actors can flag an uncertain statement. They are rules with limited coverage. Empty evidence, copied prompts, keyword lists, repetition and model failure require separate handling. A writing checklist is separate from semantic evidence. Essay, précis and journals do not receive automatic examiner marks.

**Show a failure of similarity alone.** In the synthetic check, the wrong-year sentence gave 0.8821 on the third Lahore concept. That exceeds the high cutoff. The caution downgraded this concept to uncertain. Correcting the date gave 1.0000 on that reference and no date warning. Neither number is a grade. The overall evaluation can still abstain. This is a deliberately close reference example, unsuitable as independent validation. Run `.\.venv\Scripts\python.exe -m scripts.defence_checks` from backend to reproduce the cases. No learner records are needed.

**Evidence still needed.** Recruit two qualified reviewers with permission. Collect at least 72 independent unseen responses across both pilot subjects, blinded to the system output, using multiple prompts and levels of quality. Keep paraphrases of development examples out of the test set. Freeze the model, rubric, thresholds and split before labelling. Collect independent concept labels, dates and factual issues, then adjudicate disagreements. Report agreement, precision, recall, F1, false alert rate, abstention rate, coverage, response time and representative errors. Compare a lexical baseline, pure embedding retrieval and the guarded pipeline on the same answers. Keep all unknown measurements blank. No paid model, trained-from-scratch language model, automatic CSS examiner or validated readiness prediction is claimed.
