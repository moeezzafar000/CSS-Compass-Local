# A1.13 evidence: backup, restore and a safe demo reset (M11)

Branch `feat/M11-backup-restore`, built on `fix/M09-numeric-tolerance` (A1.12b, PR 56, top of the stack 51 to 56).
Requirements: NFR-09, BR-13, NFR-16 (restore part), IT-08, BRT-10. Decision D22. Runbooks:
`docs/runbooks/backup-restore.md`, `docs/runbooks/demo-setup.md`.
All data is synthetic. Every database was a throwaway `css_compass_a113_*`; `css_compass`, `backend/storage/` and
every other database on this Mac were never read, dumped or changed. Nothing was scheduled, installed or upgraded.

## What was built

`python -m scripts.backup` with `create`, `status`, `list`, `verify`, `rotate`, `ledger-sync` and `restore`;
`python -m scripts.demo_reset`; a `BACKUP_DIR` setting. Tools used: `mongodump` / `mongorestore` 100.6.1 (already
installed), MongoDB server 6.0.4. See D22 for the design choices (sessions not backed up, restore into a clean
target only, ledger merged by union, rotation by manifest date, Git guard).

## Files

| File | What it shows |
|------|---------------|
| `rehearsal.py` | The rehearsal script (run in `backend/`: `uv run python ../docs/evidence/A1.13/rehearsal.py`). Creates a demo database with `demo_reset`, adds synthetic volume, and drives the real scripts, a real API process and the real worker. |
| `rehearsal-log.txt` | The full console log of the final run (after the last code change). |
| `rehearsal-summary.json` | The same run as numbers: sizes, step timings, what each restore did. |

## Rehearsal, 27 Dec 2026, Apple M1, 8 cores, 8 GB, local SSD, MongoDB 6.0.4

Two sizes. "Demo size" is the placeholder demo (132 documents, 5 accounts). "Volume" adds 3,000 filler students,
60,000 attempts, 60,000 evaluations, 150,000 activity events, 30,000 bookmarks and 200 PDFs of 300 KB:
**303,132 documents, 330 MB of data in MongoDB, 60 MB of files.**

| Step | Demo size | Volume |
|------|-----------|--------|
| `backup create` (inside the script) | 0.25 s | 2.0 s (database 1.9 s, files 0.2 s) |
| `backup create` (wall clock, incl. starting `uv`) | 1.4 s | 3.4 s |
| backup size on disk | 0.03 MB | 65.8 MB |
| `restore` total (inside the script) | 2.1 s | **9.2 s** (database 8.8 s, files 0.2 s, indexes 0.1 s, deletion replay 0.05 s) |
| `restore` (wall clock) | 3.4 s | about 10 s |

Against the SRS targets (NFR-09):

- **Restore 4 hours or less:** a 303,132-document database with 200 files restored in about 10 s. That is about
  1,400 times inside the limit. The filler text compresses far better than real answers would (330 MB became
  66 MB), so a real database is bigger on disk and slower, but a pilot database (a handful of students) is far
  smaller than this one. Measure again when real data exists. This is a time on one Mac, not a capacity claim.
- **Recovery point 24 hours or less:** the script can make a backup in seconds, and `status` exits 1 when the newest
  backup is older than 24 hours. **Nothing runs it daily yet**, so the recovery point is only met if someone
  schedules `create` (documented, not installed; Ahmed's choice).

## What the rehearsal showed about deletion (BR-13, NFR-16, IT-08)

The volume run requests a real deletion of `student1@example.test` through the running API (`DELETE /me`, 202), lets
the real worker purge it, and then restores three ways:

| Restore | Backup used | Ledger | `student1` after restore |
|---------|-------------|--------|--------------------------|
| A | taken **before** the deletion | newer off-host copy merged in (`ledger-sync` then `--extra-ledger`) | **gone** (replay removed it) |
| B | taken **before** the deletion | newest copy **lost** | **back** (account, 1 bookmark, 1 attempt) |
| C | taken **after** the deletion | none needed (the backup's own ledger has it) | **gone** |

B is the known limit, not a defect found late: if a deletion is requested after the last backup and the ledger
file is lost with the machine, no copy knows about it. `ledger-sync` to another place (hourly, say) and a daily
backup keep that window short. Documented in the runbook under "Limits". After every restore `sessions` was 0
(nobody is signed in) and every collection's restored document count equalled the manifest (checked by the script).

Rotation: a backup was aged 31 days by editing its manifest date (30 days cannot be waited for);
`rotate --dry-run` listed it, `rotate` removed it. Folders the script did not make are never touched (tested).

## Tests

New, all on MongoDB 6.0.4 in `_test` databases:

- `tests/test_backup_files.py` (18): private files pack and unpack (only stored PDFs; traversal, links and
  non-PDF members refused; non-empty target refused), ledger union merge (older copy cannot remove lines, torn
  last line skipped, repeat changes nothing), rotation by manifest age (29 d 23 h kept, 30 d 1 h removed, foreign
  and look-alike folders kept, stale unfinished folders cleared, dry run removes nothing), listing ignores
  unfinished backups, damaged or missing artifacts detected, Git guard, the default folder is ignored by Git.
- `tests/test_backup_restore.py` (14, need `mongodump` and `mongorestore`, skipped otherwise): create (contents,
  manifest fields, no `sessions`, owner-only files, live data unchanged), a failed backup leaves nothing and rotates
  nothing, create then rotate, `status` and the 24-hour point, restore with the deletion replay on a clean target
  (deleted student stays deleted, kept student intact, no sign-ins, files back, source database untouched), a newer
  ledger already on the host is kept, restore into the same name after the database is gone, refusal of a non-empty
  database or file folder or a wrong confirm name or a damaged archive (nothing written), a damaged ledger stops
  with "DO NOT open the app", `ledger-sync` only adds lines.
- `tests/test_demo_reset.py` (9): placeholder demo restored, PDFs and ledger cleared, other files kept, a demo
  account deleted in an earlier demo is not purged again after a reset, dry run changes nothing, the A1.8 guards
  (typed name, real account, non-demo database) still stop it and clear nothing, default storage paths refused.

The results of the whole suite are in `docs/PROGRESS.md`. CI cannot run the 14 backup/restore tests: its
`ubuntu-latest` job has no Database Tools, so they are skipped there (the other 27 run). Adding the tools to the CI
job is a change to `.github/workflows/ci.yml` that was not made (follow-up for Ahmed).

## Limits

- Not run on MongoDB 8.0 or on Windows; tools 100.6.1 only. No query or option newer than 6.0 is used.
- Not run on a second machine ("a clean host" was a clean database, folder and ledger on this Mac).
- No schedule exists; no off-host copy exists. The runbook has the commands.
- The dump is not a point-in-time snapshot (single server, no oplog), and backups are not encrypted.
- Volume numbers use filler documents that are not scored results and say nothing about marking.
