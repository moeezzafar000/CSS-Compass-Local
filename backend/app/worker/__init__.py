"""The background worker (decision D4: one simple polling process).

Run it beside the API, from backend/:

    uv run python -m app.worker            # poll every 2 seconds until Ctrl+C
    uv run python -m app.worker --once     # one cycle, then exit (handy for demos and checks)
    uv run python -m app.worker --replay-deletions   # after restoring a backup (A1.3)

Each cycle is `services.assessment_engine.run_cycle`: heartbeat, M03 deadline sweep, mirror
recovery, then marking. See docs/modules/M09.md. Then the account purge (A1.3,
services.account_deletion_service.process_due) and the M08 search sync.
"""
