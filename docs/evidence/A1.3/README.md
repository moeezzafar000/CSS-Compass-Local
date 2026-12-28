# A1.3 evidence: real account deletion within seven days

Branch `fix/M01-real-account-deletion`, from `develop` at `09efa0d` (A1.2 merged as #45). Code commit `6089b9e`.
Requirements: FR-077, BR-13, NFR-16, UC-14; tests FT-22, BRT-10, IT-08. Decisions D11 and D12.
All data is synthetic. Every run used a throwaway database (`css_compass_a13_test`,
`css_compass_a13_live`) and a temporary ledger copy, never `css_compass` or `backend/storage/`.

| File | What it shows |
|------|---------------|
| `before-fix-backend.txt` | The new and changed backend tests against the **unfixed** code. `test_me_delete.py`: 2 fail (the ledger row had no retry fields, the promise was 30 days and `backup_expiry_at` was set at request time; the ledger copy did not exist). `test_account_purge.py` cannot even import: no purge code existed. |
| `before-fix-frontend.txt` | The new screen test fails: the page said "deleted within 30 days". |
| `live-smoke.txt` | A real API process and a real polling worker. Student A requests deletion: 202, the old cookie gets 401, and the worker removes A's account, sessions, bookmarks, attempts and evaluations about 0.6 s later. Student B is untouched. The ledger row ends DONE with only the six SRS fields; the ledger copy has a REQUESTED and a DONE line with ids and times only. |
| `live-restore-rehearsal.txt` | FT-22 / BRT-10 / IT-08 with real `mongodump` and `mongorestore --drop`: a backup taken while A existed brings A back after the purge, with no ledger row. `python -m app.worker --replay-deletions` (exit 0) puts the ledger row back and deletes A again. B is untouched throughout. |
| `frontend-after.txt` | Lint, format check, all Vitest tests and the build after the fix. |
| `backend-after.txt` | Ruff and the whole pytest suite on MongoDB 6.0.4 after the fix. |

## What happens now

1. **Request** (DELETE /me, unchanged rules): a session from the last 15 minutes and the password again
   (else 403 `RECENT_LOGIN_REQUIRED`; wrong passwords count toward the 429 limit). The account becomes
   PENDING_DELETION, every session is revoked, consents are withdrawn, and the request goes into the
   `deletion_ledger` and the off-database ledger copy. If the copy cannot be written the request is undone
   (503). A second request gets 409. `complete_by` is now 7 days.
2. **Purge** (the worker, every cycle): deletes users, sessions, consents, bookmarks, activity_events,
   attempts, evaluations (by user and by the user's attempts) and review_requests for that one ObjectId,
   account row last; checks nothing is left; then DONE. Shared content is never touched.
3. **Failures**: retried at 30 s, 1 min, 2 min ... capped at 1 h, never given up; each failure is logged with the
   error class only; past 7 days it is logged as an ERROR, "OVERDUE". Leases stop two workers purging at once.
4. **Restore**: the API and worker replay the ledger copy at start-up; after a restore run
   `uv run python -m app.worker --replay-deletions` and check exit code 0 before students use the app.

## Limits that remain

- There is still no backup job, rotation or restore script (NFR-09 is Missing). The replay works with any
  restore, but nothing yet makes backups or expires them after 30 days.
- The ledger copy is a file on the same machine. If the machine itself is lost, deletions after the last off-host
  copy of that file are lost too. NFR-09 should copy it off-host with the backups and never restore an older copy
  over a newer one.
- `audit_events` keep the deleted user's id and action names (no personal content) until their 180-day TTL.
- Appends to the ledger copy from the API and worker at the same time rely on the OS append; tested on macOS only.
- Not run on MongoDB 8.0 (not installed on this Mac); CI runs 6.0. No query uses anything newer than 6.0.
- Deleting an admin account is still allowed and does not reassign the content that admin reviewed (unchanged).
- HTTPS (the other half of NFR-16) is not tested: local use only.
