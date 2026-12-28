"""A1.13 rehearsal: backup, restore and demo reset on SYNTHETIC data, with real timings.

Run in backend/ (needs a local MongoDB and the MongoDB Database Tools):

    uv run python ../docs/evidence/A1.13/rehearsal.py [--students 3000] [--out DIR]

Everything lives in throwaway databases named css_compass_a113_* (ending in _demo) and in a
temporary folder. It never touches css_compass or backend/storage. The filler documents that
give the database some volume are made-up text in the real collections: they are not scored
results and prove nothing about marking, only how long a dump and a restore take.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from bson import ObjectId
from pymongo import MongoClient

BACKEND = Path(__file__).resolve().parents[3] / "backend"
BASE = "mongodb://localhost:27017"
SOURCE_DB = "css_compass_a113_rehearsal_demo"
PASSWORD = "Passw0rd-Seed-Only"  # the documented placeholder demo password
ORIGIN = "http://localhost:5173"
PORT = 8123
FILLER_TEXT = (
    "Synthetic filler sentence about governance, policy and constitutional history, repeated "
    "to give each stored answer a realistic size. "
)


def env_for(root: Path, db: str, suffix: str = "") -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        MONGODB_URI=f"{BASE}/{db}",
        FILE_STORAGE_DIR=str(root / f"files{suffix}"),
        DELETION_LEDGER_COPY=str(root / f"ledger{suffix}.jsonl"),
        BACKUP_DIR=str(root / "backups"),
        ALLOWED_ORIGINS=ORIGIN,
    )
    return env


def run(
    args: list[str], env: dict[str, str], log: list[str], check: bool = True
) -> tuple[int, float]:
    started = time.perf_counter()
    result = subprocess.run(
        ["uv", "run", *args], cwd=BACKEND, env=env, capture_output=True, text=True
    )
    elapsed = time.perf_counter() - started
    log.append(f"$ {' '.join(args)}   (exit {result.returncode}, {elapsed:.2f} s wall clock)")
    for line in (result.stdout + result.stderr).strip().splitlines():
        if "WARNING" in line and "DeprecationWarning" in line:
            continue
        log.append(f"  {line}")
    log.append("")
    if check and result.returncode != 0:
        print("\n".join(log))
        sys.exit(f"step failed: {args}")
    return result.returncode, elapsed


def fill(db, students: int, files_dir: Path) -> dict[str, int]:
    """Synthetic volume: students, their attempts, evaluations, activity, bookmarks, PDFs."""
    now = datetime.now(UTC)
    answer = FILLER_TEXT * 2
    total = {"users": 0, "attempts": 0, "evaluations": 0, "activity_events": 0, "bookmarks": 0}
    batch: dict[str, list] = {name: [] for name in total}

    def flush() -> None:
        for name, docs in batch.items():
            if docs:
                db[name].insert_many(docs, ordered=False)
                total[name] += len(docs)
                docs.clear()

    for n in range(students):
        user_id = ObjectId()
        batch["users"].append(
            {
                "_id": user_id,
                "email_normalized": f"filler{n}@example.test",
                "name": f"Filler Student {n}",
                "role": "STUDENT",
                "status": "ACTIVE",
                "password_hash": "x",  # not a real hash: filler accounts cannot sign in
                "created_at": now,
            }
        )
        for _ in range(20):
            attempt_id = ObjectId()
            batch["attempts"].append(
                {
                    "_id": attempt_id,
                    "user_id": user_id,
                    "status": "COMPLETED",
                    "submitted_at": now,
                    "answers": [{"question_id": ObjectId(), "text": answer} for _ in range(10)],
                }
            )
            batch["evaluations"].append(
                {
                    "attempt_id": attempt_id,
                    "user_id": user_id,
                    "revision": 1,
                    "items": [{"mark": 1, "note": answer[:160]} for _ in range(10)],
                    "created_at": now,
                }
            )
        batch["activity_events"] += [
            {"user_id": user_id, "resource_id": ObjectId(), "event": "OPENED", "at": now}
            for _ in range(50)
        ]
        batch["bookmarks"] += [
            {"user_id": user_id, "resource_id": ObjectId(), "created_at": now} for _ in range(10)
        ]
        if n % 200 == 199:
            flush()
    flush()
    files_dir.mkdir(parents=True, exist_ok=True)
    for n in range(200):
        (files_dir / f"{ObjectId()}{n:08x}.pdf").write_bytes(
            b"%PDF-1.4 synthetic " + os.urandom(300_000)
        )
    return {**total, "pdf_files": 200}


def counts(db) -> dict[str, int]:
    return {n: db[n].count_documents({}) for n in sorted(db.list_collection_names())}


def size_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def student_state(db, email: str) -> dict:
    user = db.users.find_one({"email_normalized": email})
    if user is None:
        return {"account": False}
    return {
        "account": True,
        "bookmarks": db.bookmarks.count_documents({"user_id": user["_id"]}),
        "attempts": db.attempts.count_documents({"user_id": user["_id"]}),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", type=int, default=3000)
    parser.add_argument("--out", type=Path, default=Path("rehearsal-output"))
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="a113-rehearsal-"))
    client = MongoClient(BASE)
    db = client[SOURCE_DB]
    log: list[str] = [
        f"A1.13 rehearsal, {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"MongoDB {client.server_info()['version']}, synthetic data only, database {SOURCE_DB}",
        "",
    ]
    summary: dict = {}
    src = env_for(root, SOURCE_DB)
    try:
        log.append("== 1. clean demo setup: reset and seed the placeholder content ==")
        run(["python", "-m", "scripts.demo_reset", "--confirm-reset", SOURCE_DB], src, log)
        user = db.users.find_one({"email_normalized": "student1@example.test"})
        db.bookmarks.insert_one(
            {"user_id": user["_id"], "resource_id": ObjectId(), "created_at": datetime.now(UTC)}
        )
        db.attempts.insert_one({"user_id": user["_id"], "status": "COMPLETED", "answers": []})
        summary["small_backup"] = run_cycle("demo-size", root, src, log, with_deletion=False)

        log.append("== 2. add synthetic volume ==")
        started = time.perf_counter()
        summary["volume"] = fill(db, args.students, root / "files")
        log.append(f"filled in {time.perf_counter() - started:.1f} s: {summary['volume']}")
        log.append(
            f"database size on disk: {db.command('dbStats')['storageSize'] / 1e6:.0f} MB storage, "
            f"{db.command('dbStats')['dataSize'] / 1e6:.0f} MB data; files {size_mb(root / 'files'):.0f} MB"
        )
        log.append("")
        summary["volume_backup"] = run_cycle("volume", root, src, log, with_deletion=True)
    finally:
        client.drop_database(SOURCE_DB)
        for name in client.list_database_names():
            if name.startswith("css_compass_a113_"):
                client.drop_database(name)
        shutil.rmtree(root, ignore_errors=True)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "rehearsal-log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
        (args.out / "rehearsal-summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
    print("\n".join(log))


def run_cycle(
    label: str, root: Path, src: dict[str, str], log: list[str], with_deletion: bool
) -> dict:
    client = MongoClient(BASE)
    db = client[SOURCE_DB]
    result: dict = {"label": label}
    log.append(f"== backup ({label}) ==")
    _, create_s = run(["python", "-m", "scripts.backup", "create"], src, log)
    result["create_wall_seconds"] = round(create_s, 2)
    newest = sorted((root / "backups").glob("css-compass-backup-*"))[-1]
    manifest = json.loads((newest / "manifest.json").read_text())
    result["backup_mb"] = round(size_mb(newest), 2)
    result["documents"] = sum(manifest["collections"].values())
    result["files"] = manifest["files"]
    result["create_timings"] = manifest["timings_seconds"]
    run(["python", "-m", "scripts.backup", "verify", "latest"], src, log)
    first_backup = newest.name
    email = "student1@example.test"

    if with_deletion:
        log.append("== real deletion through the running API and the worker ==")
        server = subprocess.Popen(
            ["uv", "run", "uvicorn", "app.main:app", "--port", str(PORT)],
            cwd=BACKEND,
            env=src,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{PORT}", headers={"Origin": ORIGIN}, timeout=30
            ) as http:
                for _ in range(60):
                    try:
                        if http.get("/api/v1/health/live").status_code == 200:
                            break
                    except httpx.HTTPError:
                        time.sleep(0.5)
                login = http.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
                header = {"X-CSRF-Token": login.json()["csrf_token"]}
                response = http.request(
                    "DELETE",
                    "/api/v1/me",
                    headers=header,
                    json={"password": PASSWORD, "confirm": "DELETE"},
                )
                log.append(f"DELETE /me as {email}: HTTP {response.status_code}")
        finally:
            server.terminate()
            server.wait(timeout=30)
        run(["python", "-m", "app.worker", "--once"], src, log)
        result["source_after_deletion"] = student_state(db, email)
        log.append(f"source database after the purge: {result['source_after_deletion']}")
        offsite = str(root / "offsite" / "deletion-ledger.jsonl")
        run(["python", "-m", "scripts.backup", "ledger-sync", offsite], src, log)
        log.append("")
        log.append("== second backup, taken after the deletion ==")
        time.sleep(1.1)  # backup folders are named to the second
        run(["python", "-m", "scripts.backup", "create"], src, log)
        newest = sorted((root / "backups").glob("css-compass-backup-*"))[-1]
        second_backup = newest.name
    else:
        second_backup = None

    restores = [
        (
            "A",
            first_backup,
            ["--extra-ledger", offsite] if with_deletion else [],
            "backup taken BEFORE the deletion, with the newest ledger copy merged in",
        )
    ]
    if with_deletion:
        restores += [
            ("B", first_backup, [], "same backup, but the newest ledger copy is lost (limit)"),
            ("C", second_backup, [], "backup taken AFTER the deletion, no other ledger needed"),
        ]
    result["restores"] = {}
    for key, backup_name, extra, text in restores:
        target = f"css_compass_a113_{label.replace('-', '')}_{key.lower()}_demo"
        env = env_for(root, target, suffix=f"-restore-{label}-{key}")
        env["BACKUP_DIR"] = src["BACKUP_DIR"]
        log.append(f"== restore {key} ({label}): {text} ==")
        report = root / f"report-{label}-{key}.json"
        code, wall = run(
            [
                "python",
                "-m",
                "scripts.backup",
                "restore",
                backup_name,
                "--confirm-target",
                target,
                "--report",
                str(report),
                *extra,
            ],
            env,
            log,
            check=False,
        )
        tdb = client[target]
        entry: dict = {"description": text, "exit_code": code, "wall_seconds": round(wall, 2)}
        if report.exists():
            rep = json.loads(report.read_text())
            entry["timings_seconds"] = rep["timings_seconds"]
            entry["within_4_hour_limit"] = rep["within_limit"]
            entry["deletion_replay"] = rep["deletion_replay"]
        entry["student1_after_restore"] = student_state(tdb, email)
        entry["sessions_after_restore"] = tdb.sessions.count_documents({})
        entry["documents_after_replay"] = sum(counts(tdb).values())
        entry["files_restored"] = len(list(Path(env["FILE_STORAGE_DIR"]).glob("*.pdf")))
        log.append(
            f"student1 in the restored database: {entry['student1_after_restore']}; "
            f"sign-ins restored: {entry['sessions_after_restore']}; files: {entry['files_restored']}"
        )
        log.append("")
        result["restores"][key] = entry
        client.drop_database(target)

    log.append("== rotation (a backup aged 31 days by editing its manifest date) ==")
    aged = sorted((root / "backups").glob("css-compass-backup-*"))[0]
    manifest_path = aged / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["created_at"] = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    manifest_path.write_text(json.dumps(manifest))
    run(["python", "-m", "scripts.backup", "rotate", "--dry-run"], src, log)
    run(["python", "-m", "scripts.backup", "rotate"], src, log)
    result["rotated_aged_backup"] = not aged.exists()
    client.close()
    return result


if __name__ == "__main__":
    main()
