# Runbook: back up and restore (NFR-09, BR-13, NFR-16)

Code: `backend/scripts/backup.py` (command line), `backup_files.py`, `backup_mongo.py`. Tests:
`backend/tests/test_backup_files.py`, `test_backup_restore.py`. Decision D22. Measured times:
`docs/evidence/A1.13/`.

SRS targets: recovery point **24 hours or less** (a backup at least daily), restore **4 hours or less**,
backup files **rotate within 30 days**, and **deleted accounts must not come back** after a restore.

Nothing here runs by itself. You decide if and when to schedule it (examples below, not installed).

## What a backup holds

One folder per backup in `BACKUP_DIR` (default `backend/storage/backups/`, which Git ignores), named
`css-compass-backup-<UTC time>`:

| File | Content |
|------|---------|
| `database.archive.gz` | `mongodump` of the one database in `MONGODB_URI`, every collection **except `sessions`** |
| `files.tar` | every stored PDF from `FILE_STORAGE_DIR` (`<32 hex>.pdf` only) |
| `deletion-ledger.jsonl` | a copy of `DELETION_LEDGER_COPY` (ids, times and event names, no personal content) |
| `manifest.json` | time, database name, server and tool versions, document counts, file count, sizes, SHA-256 of the three files, step timings. Written last: a folder without it is an unfinished backup and is ignored |

- **Sessions are left out on purpose.** Restoring an old backup must not bring back sign-ins that were ended
  afterwards (logout, deactivation, deletion). After a restore every student signs in again.
- Backups hold student answers and password hashes. Folders and files are created owner-only (mode 700/600 on
  macOS and Linux; Windows uses the folder's normal permissions, so keep `BACKUP_DIR` in your own profile).
- **They stay out of Git.** The script refuses a `BACKUP_DIR` inside the repository unless Git ignores it, and
  `.gitignore` already covers `backend/storage/`.
- Order of work: database, then files, then the ledger. Every file a dumped record points to is then in the
  copy, and the ledger knows every deletion the dumped database might still hold. MongoDB here is a single
  server, so the dump is **not a snapshot of one instant**: if students are saving at that moment, collections
  can differ by a few seconds of work. Back up when the demo is quiet where you can.

## Needs: MongoDB Database Tools

`mongodump` and `mongorestore` are a separate download from the server. The script does not install anything;
it stops with a message if they are missing.

- macOS: `brew install mongodb-database-tools`. Do not run `brew upgrade`. This Mac has 100.6.1.
- Windows: the MSI from <https://www.mongodb.com/try/download/database-tools>, then a new terminal.
- Use a tools release that supports your server version (see MongoDB's compatibility table on that page).
  **Run and recorded here: tools 100.6.1 with server 6.0.4 only. MongoDB 8.0 was not run.**

## Back up

In `backend/` (same on macOS and PowerShell):

```bash
uv run python -m scripts.backup create     # back up, then remove backups older than 30 days
uv run python -m scripts.backup status     # newest backup and its age; exit 1 if older than 24 hours
uv run python -m scripts.backup list
uv run python -m scripts.backup verify latest
uv run python -m scripts.backup rotate --dry-run
```

`create` rotates only after the new backup is written and checked, so a failing run never deletes the last good
backup. Rotation reads the age from `manifest.json` (not the file dates), removes only folders this script
made, and also clears unfinished `.incomplete-*` folders older than a day. A failed `create` exits 1 and leaves
nothing behind. `status` is the check for the 24-hour recovery point: run it from whatever you use to monitor.

### Off the machine

A backup on the same disk does not survive losing the disk. Copy `BACKUP_DIR` somewhere else after each run
(another disk, a USB drive, a cloud folder you trust with student answers). Examples, adjust the paths:

```bash
rsync -a --delete-after backend/storage/backups/ /Volumes/BackupDisk/css-compass/
```

```powershell
robocopy backend\storage\backups D:\css-compass-backups /MIR
```

**The deletion ledger needs its own, more frequent copy.** A deletion requested after the last backup is in
neither the backup nor (if the machine is lost) the ledger file. Keep a second copy of the ledger that is merged
and never overwritten:

```bash
uv run python -m scripts.backup ledger-sync /Volumes/BackupDisk/css-compass/deletion-ledger.jsonl
```

`ledger-sync` adds the lines the destination lacks and never removes any, so an older run cannot undo a newer
one. Run it after the backup, or hourly if you want a short window. On restore pass that file with
`--extra-ledger`.

### Scheduling (your choice, nothing installed)

Daily example, macOS or Linux crontab (`crontab -e`), 02:30:

```
30 2 * * * cd /path/to/CSS-Compass-AI/backend && uv run python -m scripts.backup create && uv run python -m scripts.backup ledger-sync /path/to/offsite/deletion-ledger.jsonl
```

Windows Task Scheduler (PowerShell), same time:

```powershell
schtasks /Create /SC DAILY /ST 02:30 /TN "The Aspirant backup" /TR "cmd /c cd /d C:\path\to\CSS-Compass-AI\backend && uv run python -m scripts.backup create"
```

## Restore

Restore always goes into a **clean target** and never uses `--drop`:

- the database named in `MONGODB_URI` must not exist or be empty,
- the folder in `FILE_STORAGE_DIR` must not exist or be empty,
- `--confirm-target` must repeat that database name,
- the ledger at `DELETION_LEDGER_COPY` may already exist: the backup's lines (and any `--extra-ledger` files) are
  **added** to it, never replacing it, so an older copy can never roll a newer one back.

1. Stop the API and the worker. Start MongoDB.
2. Point the environment at the target (a rehearsal uses new names; a real recovery on a clean host uses the
   normal names). macOS:

   ```bash
   export MONGODB_URI=mongodb://localhost:27017/css_compass_restored
   export FILE_STORAGE_DIR=$HOME/css-restore/files
   export DELETION_LEDGER_COPY=$HOME/css-restore/deletion-ledger.jsonl
   ```

   PowerShell: `$env:MONGODB_URI = "mongodb://localhost:27017/css_compass_restored"` and the same for the others.
3. In `backend/`:

   ```bash
   uv run python -m scripts.backup restore latest --confirm-target css_compass_restored \
     --extra-ledger /path/to/offsite/deletion-ledger.jsonl --report restore-report.json
   ```

   (`latest`, a folder name from `list`, or a path. Leave `--extra-ledger` out if there is no newer copy.)
4. The command checks the backup's checksums, restores, compares every collection's document count with the
   manifest, unpacks the files, merges the ledger, creates the indexes and then **runs the deletion replay**
   (A1.3). It prints `READY` only when the replay finished. On any other ending it exits 1; do **not** open the
   app. If it says the replay failed, fix the cause and run `uv run python -m app.worker --replay-deletions`
   until it exits 0.
5. Start the API and the worker. Check `GET /api/v1/health/ready`. Students sign in again.

The API and the worker also replay the ledger at every start, as an extra guard.

If a restore stops half way, the target holds a partial restore. Drop that database and the file folder
yourself, then run it again; the script will not do that for you.

## Rotation, the ledger and the 35 days

Backups are removed after 30 days. A finished deletion's ledger line is kept for 35 days (`BACKUP_RETENTION`
in `account_deletion_service.py`), five days longer than any backup that might still hold the account.
`uv run python -m app.worker --replay-deletions --compact` drops lines whose backups have all expired; run it
with the API and the worker stopped, and only if you rotate backups as above.

## Limits

- A deletion requested after the last backup, when **both** the machine and the ledger file are lost, comes
  back with the restored account (the rehearsal shows this as restore B). `ledger-sync` to another place
  shortens that window; it cannot close it.
- The dump is not a point-in-time snapshot (single server, no oplog). See the order of work above.
- Backups are on the same disk unless you copy them. Encrypting them is not done here.
- The restore time of a large database is dominated by `mongorestore`. The times in `docs/evidence/A1.13/` are
  for synthetic data on this Mac; a pilot database should be measured again.
- Not run on MongoDB 8.0, on Windows, or by CI (the tests skip when the Database Tools are not installed, and the
  CI image does not have them).
