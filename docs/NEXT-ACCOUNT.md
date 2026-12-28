# The Aspirant | Local handover

29 December 2026 · Application commit `cf73bb2` on `integration/the-aspirant` · Original main at `d134a49`

Start with [the work report](WORK-SINCE-ASTRA.md), [file inventory](CHANGE-INVENTORY.md), [Assistant evidence](ASSISTANT-CHECKS.md) and [SRS source](SRS-SOURCE.md). The earlier handover remains in Git at d134a49.

## Run the isolated preview

Use the new full-history checkout on this PC. The original checkout, its main branch and learner data have been preserved.

```powershell
Set-Location -LiteralPath (Join-Path $HOME 'Documents\Codex\2026-12-29\new-chat-3\Aspirant')
git status -sb
git log -4 --oneline
```

Open [the preview](http://127.0.0.1:5196/login). If it has stopped, double-click Start-Preview.cmd. Wait for both search and assessment to be ready. Create a student account for an empty dashboard or use the private test logins in `runtime\qa\storage\pilot-accounts.txt` for the student and review roles. Never commit credentials. Stop-Preview.cmd stops the preview. The web app uses port 5196, the API 8036 and the QA database 27196. Start-Compass.cmd targets the separate persistent installation. Do not run acceptance scripts against it.

A Git checkout excludes Python and Node installations, MongoDB binaries and databases, model caches, uploaded files, secrets and local paper PDFs. The prepared preview on this PC has those local dependencies. Consult [PILOT.md](../PILOT.md) before preparing a fresh installation. Open the [viva deck](../CSS_Compass_Viva.html) and select the preview port during a demo.

## Verify changes

- Ask the 24 [Assistant cases](ASSISTANT-CHECKS.md) on disposable users, respecting the 20-request hourly limit per student. Check citation text and topic ownership. Verify that the 1957 draft correction cites 1940. The current Islamic Studies probe has insufficient support.
- Try a mixed session, refresh a flagged item and submit it once. Match the raw marks, answer counts and family percentages to Progress. Check the date reset and follow the next topic into practice. Keep the existing descriptive evaluation intact.
- With the isolated preview running, use the following in a dedicated PowerShell window from the new checkout. The release script creates and changes test records. Keep all real student data outside this profile.

```powershell
$env:ASPIRANT_ISOLATED='1'
$env:DISPOSABLE_COMPASS='I_CREATED_THIS_TEST_INSTALL'
Set-Location backend
.\.venv\Scripts\python.exe -m scripts.check_portals
.\.venv\Scripts\python.exe -m scripts.verify_release
Set-Location ..\frontend
$env:VITE_ASPIRANT_ISOLATED='1'
$env:VITE_ALL_RESOURCES='1'
..\runtime\node.exe node_modules/vitest/vitest.mjs run --mode pilot-live src/test/portals.live.test.tsx --pool=threads --maxWorkers=1 --testTimeout=180000
```

For backend pytest use a third, disposable MongoDB instance. Inspect backend/tests/conftest.py first because it drops its test database. Never aim it at the preview or normal database. The dedicated pytest process on 27197 was stopped after this run. The 15 skipped tests and remaining browser coverage are detailed in the report.

## Pending integration

1. Verify the branch on [the supplied GitHub origin](https://github.com/moeezzafar000/CSS-Compass-Local) against the current local HEAD. A local commit alone does not establish publication. The session's Git transport could not reach the remote.
2. Obtain the second repository URL or local path and branch. The archived pilot and another working copy of the same origin are not confirmed team inputs. Compare both histories and retain both tips before resolving overlapping changes. Do not overwrite main or force-push.
3. The tool-specific development instructions have been replaced by CONTRIBUTING.md. Preserve historical evidence. Confirm scope with the owner before changing collaborator access, installations or history.
4. After integration run the matrix in SRS-SOURCE.md again and add exact merge and remote hashes to the report. Independent Astra review, external link checks and official backup and restore with MongoDB Database Tools remain outstanding.
