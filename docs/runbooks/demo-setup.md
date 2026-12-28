# Runbook: clean demo setup and reset

For the demonstration and the five-student walkthrough. Code: `backend/scripts/demo_reset.py`, built on
`backend/scripts/seed.py` (A1.8 guards, decision D17). Tests: `backend/tests/test_demo_reset.py`.
The reset itself uses the made-up placeholder content. `demo.sh` then loads any content batches on top
(`scripts.load_content`, `docs/modules/M11.md`, "Content batches").

## Fastest start (macOS)

`bash backend/scripts/demo.sh` does everything below in one go: it uses a separate demo database
(`css_compass_a3_demo`) and demo-only storage, sets `NEWS_CLASSIFIER_ENABLED=true` (the trained news sorter, D39, demo only; without its model file the keyword rules sort the news), runs `uv sync --group semantic` (the real model; a plain `uv sync`
removes it), resets with the guarded script, starts the API, the worker and the website, and waits until they answer.
`Ctrl+C` stops them; `--no-reset` starts again on the data you have. To rehearse on another copy of the code (for
example a branch checked out in a second folder) without touching your demo data, give it its own database:
`DEMO_DB_NAME=css_compass_rehearsal_demo bash backend/scripts/demo.sh` (the name must end in `_demo`; a second folder
also has its own `backend/storage`, so copy the content batches and the news model there first). The talking script is
`docs/runbooks/demo-script.md`; its rehearsal is `docs/evidence/A3/`.

## One-time setup from a fresh clone

Follow the README (MongoDB, `.env`, `uv sync`, `npm install`). Then give the demo its own database and its own
storage, so it can never touch real data. In `backend/`, macOS:

```bash
export MONGODB_URI=mongodb://localhost:27017/css_compass_demo
export FILE_STORAGE_DIR=$PWD/storage/demo/files
export DELETION_LEDGER_COPY=$PWD/storage/demo/deletion-ledger.jsonl
```

PowerShell:

```powershell
$env:MONGODB_URI = "mongodb://localhost:27017/css_compass_demo"
$env:FILE_STORAGE_DIR = "$PWD\storage\demo\files"
$env:DELETION_LEDGER_COPY = "$PWD\storage\demo\deletion-ledger.jsonl"
```

(Put the same three lines in `.env` if the demo machine is only used for the demo. `backend/storage/` is
ignored by Git.) Then start the API, the worker and the frontend as in the README, in terminals that have these
variables.

## Reset

Stop the API and the worker, then in `backend/` with the demo variables set:

```bash
uv run python -m scripts.demo_reset --dry-run                                # check, change nothing
uv run python -m scripts.demo_reset --confirm-reset css_compass_demo         # reset
```

It drops the demo database, loads the placeholder subjects, notes, questions, rubrics and five demo accounts
(`student1@example.test` to `student3@example.test`, `admin@example.test`, `reviewer@example.test`; the printed
password is made up), **published**, and clears what the demo kept outside MongoDB: the PDFs it stored and its
deletion ledger copy. Start the API and the worker again and sign in.

Then, if there are batches in `backend/storage/content-batches`, load them and build the search index (with
`SEMANTIC_MODEL_ENABLED=true` and `uv sync --group semantic`):

```bash
uv run python -m scripts.load_content --dry-run
uv run python -m scripts.load_content
uv run python -m scripts.index_resources
```

Why the ledger too: the demo accounts get the same ids after every reset. If a demo student deleted their
account in a rehearsal, the old ledger line would delete the new demo student again at the next start. (The
test `test_a_demo_account_deleted_in_an_earlier_demo_is_not_purged_after_the_reset` covers this.)

## What it refuses

The A1.8 rules are unchanged and run first, and two more are added:

- the database name must end in `_demo` or `_test`, and `--confirm-reset` must repeat it in full;
- no account outside `@example.test` may exist in it;
- `FILE_STORAGE_DIR` and `DELETION_LEDGER_COPY` must not be the **default** locations, which hold the real
  files and the real ledger (the new rules);
- it deletes only files named like the app's own (`<32 hex>.pdf`, `*.part`) and the one ledger file, nothing else.

`--dry-run` runs every check and prints the import table and what it would clear.

## Before a demonstration

1. Reset as above and sign in as `student1@example.test` to see the placeholder content.
2. Take a backup (`docs/runbooks/backup-restore.md`) if you want to return to this exact state without a reset.
3. Remember that without batches it is placeholder content (`[Placeholder]`). Batches are not in Git: copy the
   `content-batches` folder to another machine by hand.

## Two small steps for the batch files on Ahmed's Mac (D63)

**Distinct titles for the four third-party sources.** In the batch `2026-12-27-past-papers-third-party` all four
sources had the same title, so the admin source list could not tell them apart. Run once, from `backend/`, then run
`demo.sh` again (it reloads the batches); it changes only the `title` column and can be run twice safely:

```
uv run python -m scripts.retitle_third_party_sources storage/content-batches/2026-12-27-past-papers-third-party/sources.csv
```

(The batch folders are not in Git, so this edits only the file you name. A copy in a worktree was already changed.)

**Adding current affairs by hand.** The project holds no real, sourced Pakistani news that its data rules allow to be
shown (the training headlines are old foreign datasets, the feed fixtures are made up, and no feed is permitted), so the
demo starts with Current affairs empty and nothing is invented. To show the page, sign in as `admin@example.test`, open
**Current affairs** (admin) and press **New item** three to five times. Give each a real headline, one-sentence summary,
source name, the link to the article, its date and a category, then Save, Submit and Approve it. Use only articles
you are allowed to link to; write the summary in your own words. Items are kept in the demo database, so a reset clears them.
