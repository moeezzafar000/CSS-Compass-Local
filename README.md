# The Aspirant

A CSS preparation workspace for students, content administrators and authorized reviewers. Read the [Windows guide](PILOT.md), [work report](docs/WORK-SINCE-ASTRA.md), [functional and nonfunctional requirements](docs/The_Aspirant_FR_NFR.md), [SRS source](docs/SRS-SOURCE.md) and [handover](docs/NEXT-ACCOUNT.md).

For a separate Windows preview, run Start-Preview.cmd and open [The Aspirant](http://127.0.0.1:5196/login). The normal learner installation uses Start-Compass.cmd and port 5189. Never run release checks against learner storage. See [assessment rules](docs/AI-Assessment.md) for the distinction between practice estimates and examiner feedback.

## Upstream development reference

The remaining instructions describe the original development setup. They use separate defaults and should be kept apart from this demo.

CSS exam preparation web app (Final Year Project).

- **Frontend:** React 19 + Vite + TypeScript + Tailwind (`frontend/`)
- **Backend:** Python 3.12 + FastAPI + PyMongo, managed with uv (`backend/`)
- **Database:** MongoDB, installed natively (no Docker). **Minimum supported version: 6.0.**

See [CONTRIBUTING.md](CONTRIBUTING.md) for conventions and module ownership, and
[docs/decisions.md](docs/decisions.md) for deviations from the SRS.

## Repository layout

```
frontend/            React app (src/api, src/features/*, src/components)
backend/app/         FastAPI app: api -> services -> repositories; schemas, worker, ai
backend/scripts/     One-off scripts (seeding, maintenance)
backend/tests/       pytest
data/fixtures/       Small seed/test data committed to git
experiments/         Notebooks and AI experiments (not imported by the app)
docs/                modules/, evidence/, viva/, decisions.md
```

## Prerequisites

| Tool | Version | macOS | Windows |
|------|---------|-------|---------|
| Git | any recent | `xcode-select --install` | [git-scm.com](https://git-scm.com/download/win) |
| Node.js | 22 LTS | [nvm](https://github.com/nvm-sh/nvm) | [nvm-windows](https://github.com/coreybutler/nvm-windows) |
| uv | latest | `brew install uv` | `winget install astral-sh.uv` |
| Python | 3.12 | installed by uv automatically | installed by uv automatically |
| MongoDB | 6.0 or 8.0 | Homebrew (below) | MSI installer (below) |

## 1. Install MongoDB (native)

### macOS (Homebrew)

```bash
brew tap mongodb/brew
brew install mongodb-community@6.0     # or mongodb-community@8.0
brew services start mongodb-community@6.0
brew install mongosh                    # shell, if not already installed
mongosh --eval "db.version()"           # should print 6.0.x / 8.0.x
```

An existing unversioned Homebrew install (`mongodb-community`, started with
`brew services start mongodb-community`) works too, as long as it is 6.0 or newer.

### Windows (MSI)

1. Download **MongoDB Community Server** (version 8.0 or 6.0, platform Windows, package `msi`)
   from <https://www.mongodb.com/try/download/community>.
2. Run the installer: choose **Complete**, keep **Install MongoD as a Service** checked
   (runs automatically on boot). MongoDB Compass is optional.
3. Install **mongosh** from <https://www.mongodb.com/try/download/shell> (MSI).
4. Verify in PowerShell:
   ```powershell
   Get-Service MongoDB          # Status should be Running
   mongosh --eval "db.version()"
   ```
   If the service is stopped: `Start-Service MongoDB` (from an admin PowerShell).

## 2. Configure environment

macOS:

```bash
cp .env.example .env
```

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
```

Leave values blank to use defaults (`MONGODB_URI` defaults to
`mongodb://localhost:27017/css_compass`). Never commit `.env`.

## 3. Backend

The commands are the same on macOS and Windows (`uv` handles the virtualenv):

```bash
cd backend
uv sync                                        # creates .venv with Python 3.12 + deps
uv run uvicorn app.main:app --reload --port 8000
```

Check: <http://localhost:8000/api/v1/health/live> returns `{"status":"ok"}`.
API docs: <http://localhost:8000/docs>.
Admin readiness check (MongoDB, model, worker): `GET /api/v1/health/ready`.

Marking worker (second terminal, also in `backend/`): `uv run python -m app.worker`. It marks
submitted attempts and closes timed-out ones; without it, results stay "waiting to be marked".

### Demo data and the import script

The same script (`backend/scripts/seed.py`) loads the made-up demo data and, later, reviewed content.
Run it in `backend/`. Commands work the same on macOS and Windows.

```bash
uv run python -m scripts.seed --dry-run     # check the files, say what would change, write nothing
uv run python -m scripts.seed               # import everything as DRAFT
uv run python -m scripts.seed --publish     # placeholder demo data only: publish it straight away
```

To start a demo database from nothing, point `MONGODB_URI` at a database whose name ends in `_demo`
(for example `mongodb://localhost:27017/css_compass_demo`) and add `--reset --confirm-reset css_compass_demo`.
`--reset` drops the whole database, so it refuses any other name, refuses to run unless you type the database
name back, and refuses a database that holds a real (non-`@example.test`) account.

Loads 6 compulsory subjects with topics, resources, 5 lecture links, 30 MCQs, 6 descriptive
prompts (Pakistan Affairs and Current Affairs) with rubrics, past-paper-style questions, and
demo accounts (`student1@example.test` to `student3@example.test`, `admin@example.test`,
`reviewer@example.test`; the password is printed by the script). It refuses any MongoDB that is
not on this machine. **All content is placeholder** (marked `[Placeholder]` and
`seed_set: "placeholder"`) until the team swaps in real content.

How the import protects the data (details: `docs/modules/M11.md`, decision D17):

- **Everything is checked before the first write**: repeated keys, topics from another subject, unknown
  source kinds, lecture links that are not YouTube, past-paper questions without an official paper source,
  unknown fields, files with a byte-order mark. A mistake stops the run and is listed with file and key.
- **Content arrives as a DRAFT** (SRS 3.4: only PUBLISHED content reaches students). A person submits and
  approves each item in the admin screens. `--publish` is refused for real content.
- **Approved or edited records are never overwritten.** If a file differs from one, the run stops and lists it.
  Running the same import again changes nothing.
- **The dry run uses the same plan as the real run**, so the counts match. A failing write is undone.

To use real content, put the nine JSON files in `data/content/` and the sources CSV beside them (same shapes as
`data/fixtures/`, rules in `docs/modules/M11.md`), then run `--fixtures ../data/content --manifest ../data/content/sources.csv`, dry run
first. Do not import into a database that holds the placeholder set: the import refuses to mix them. Files are
never stored by the import (`file_key` stays empty).

### Backup, restore and the demo reset

`backend/scripts/backup.py` backs up the database, the private files and the deletion ledger, keeps them 30
days and restores them into a clean target (the deletion replay runs before the data is called ready). It needs
MongoDB's Database Tools (`mongodump`, `mongorestore`), which are a separate download. Nothing is scheduled for
you. `backend/scripts/demo_reset.py` puts a demo environment back to the placeholder content, with its own files
and ledger. Steps and examples: [docs/runbooks/backup-restore.md](docs/runbooks/backup-restore.md) and
[docs/runbooks/demo-setup.md](docs/runbooks/demo-setup.md).

```bash
uv run python -m scripts.backup create        # in backend/
uv run python -m scripts.backup status        # exit 1 if the newest backup is older than 24 hours
```

## 4. Frontend

macOS:

```bash
cd frontend
nvm use            # reads ../.nvmrc (22)
npm install
npm run dev
```

Windows (PowerShell; nvm-windows does not read `.nvmrc`):

```powershell
cd frontend
nvm install 22
nvm use 22
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api/*` to the backend on port 8000, so the
page should show **API is live** when the backend is running.

## Lint and test

| Task | Command (run inside the folder) |
|------|---------------------------------|
| Backend lint | `cd backend && uv run ruff check . && uv run ruff format --check .` |
| Backend format | `cd backend && uv run ruff format .` |
| Backend tests | `cd backend && uv run pytest` |
| Frontend lint | `cd frontend && npm run lint` |
| Frontend format | `cd frontend && npm run format` |
| Frontend tests | `cd frontend && npm test` |

On Windows PowerShell 5, replace `&&` with `;` (or run each command separately).

CI (`.github/workflows/ci.yml`) runs Ruff, pytest (against a MongoDB 6.0 service), ESLint
and Vitest on every pull request to `develop` and `main`.

## Troubleshooting

- **`ServerSelectionTimeoutError`**: MongoDB is not running. macOS: `brew services list`;
  Windows: `Get-Service MongoDB`.
- **Port 8000 or 5173 in use**: stop the other process, or change the port
  (and the proxy target in `frontend/vite.config.ts`).
- **Line endings on Windows**: `.gitattributes` forces LF in the repo. If Prettier/Ruff
  report every line changed, run `git config core.autocrlf false` and re-checkout.
