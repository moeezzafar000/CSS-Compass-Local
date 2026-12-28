# CLAUDE.md: CSS Compass AI

CSS exam prep web app (FYP). React 19 + Vite + TS + Tailwind + shadcn/ui + TanStack Query +
Recharts (frontend); Python 3.12 + uv + FastAPI + Pydantic v2 + PyMongo **sync** (backend);
native MongoDB (no Docker, min **6.0**); spaCy `en_core_web_sm`, sentence-transformers
`all-MiniLM-L6-v2`, scikit-learn (AI). Tests: pytest, Vitest, Playwright. Lint: Ruff, ESLint, Prettier.
Deviations from the SRS: `docs/decisions.md`.
Routes, request/response shapes and collections: the API Contracts & Database Design doc,
https://claude.ai/artifact/11HcpSSGRNAjMf8repRgjH. The SRS wins over the contracts
doc; record any difference in `docs/decisions.md` and fix the doc to match.

## Module ownership

| Owner | Modules |
|-------|---------|
| Ahmed | M01 users · M04 recommendations · M10 admin · M12 analytics |
| Malik | M02 study material · M05 rubric answer evaluation · M08 assistant · M09 assessment engine |
| Abdul Moiz | M03 practice/quiz · M06 topic analysis · M07 current affairs · M11 data/storage · M13 YouTube lectures |

Ahmed is on macOS; Malik and Abdul Moiz are on Windows. Commands must work on both.

## Layout rule

```
backend/app/api/          routes: parse request, call ONE service, return schema. No DB, no logic.
backend/app/services/     business logic; calls repositories and ai/
backend/app/repositories/ the ONLY place that touches PyMongo
backend/app/schemas/      Pydantic v2 request/response models (shared contract)
backend/app/ai/           spaCy / sentence-transformers / sklearn wrappers
backend/app/worker/       simple polling background worker
frontend/src/api/         typed fetch functions; components never call fetch directly
frontend/src/features/<x> one folder per feature (auth, materials, practice, feedback,
                          progress, admin, news, lectures)
frontend/src/components/  shared UI (shadcn/ui lives here)
```

Flow is always **routes -> services -> repositories**. Never skip a layer or call upward.

## Commands

Backend (same on macOS and Windows; run in `backend/`):

```
uv sync                                          # install
uv run uvicorn app.main:app --reload --port 8000 # run
uv run ruff check . && uv run ruff format --check .   # lint
uv run ruff format .                             # format
uv run pytest                                    # test
```

Frontend (run in `frontend/`):

```
nvm use            # macOS (reads .nvmrc)
nvm use 22         # Windows (nvm-windows)
npm install
npm run dev        # http://localhost:5173, proxies /api -> :8000
npm run lint
npm run format
npm test
```

On Windows PowerShell 5, use `;` instead of `&&`. MongoDB: macOS `brew services start
mongodb-community`; Windows `Start-Service MongoDB` (admin PowerShell).

## Coding standards

- Python: snake_case functions/variables/modules, PascalCase classes, type hints on every
  function signature. Ruff must pass.
- React: PascalCase component files and names (`HealthPage.tsx`), camelCase hooks/utils.
  `@/` alias maps to `frontend/src`. ESLint and Prettier must pass.
- Route handlers stay **under 20 lines**; move logic into a service.
- API prefix is `/api/v1`. Use these error codes only, with a clear `detail`:
  `401` unauthenticated · `403` forbidden · `404` not found · `409` conflict/duplicate ·
  `422` validation · `429` rate limited · `503` dependency (Mongo/model) unavailable.
- **Never return a fallback score of 0.** If evaluation/scoring fails, raise an error
  (usually 503) or return an explicit "not scored" status. A fake 0 is indistinguishable
  from a real result.
- Every new endpoint gets a pytest; every new feature component gets a Vitest test.

## Commits and PRs

- Format: `type(Mxx): summary`. Types: feat, fix, refactor, test, docs, chore.
  Example: `feat(M03): add timed quiz endpoint`. Use `chore(repo): ...` for cross-cutting work.
- Branch from `develop`; PRs target `develop`. CI must be green.
- Ahmed is the only approver (CODEOWNERS). Squash and merge only.

## Model guide (shared account, so keep usage low)

| Model | Use for |
|-------|---------|
| **Sonnet** (default) | Everyday coding |
| **Opus** | Schemas, API contracts, M05/M09 logic, bugs Sonnet failed twice |
| **opusplan** | Planning a new feature |
| **Haiku** | Seed data, docs, small edits |
| **Fable** | Only for rare blockers Opus cannot solve |

`/clear` between tasks. `/compact` in long sessions. Keep prompts scoped to one module.

## DO NOT

- Add a new dependency or MongoDB collection without noting it in the PR description.
- Edit `backend/app/schemas/` or `CLAUDE.md` without team agreement.
- Accept a score, mark or role from the client; the server computes them (SRS 5.3).
- Commit real student answers or personal data; use synthetic fixtures in `data/fixtures`.
- Put secrets in code. Config goes in `.env` (names listed in `.env.example`).
- Edit files outside your module without telling the owner.
- Use MongoDB features newer than 6.0. Code must work on 6.0 and 8.0 (CI runs 6.0).
  No `$percentile`/`$median` or compound wildcard indexes (7.0+), no client-level
  `MongoClient.bulk_write` (8.0+).
