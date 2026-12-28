"""Run the three isolated rehearsal processes in one terminal."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    env = dict(
        os.environ,
        MONGODB_URI="mongodb://127.0.0.1:27017/css_compass_moeez_pilot",
        SEMANTIC_MODEL_ENABLED="true",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        COMPASS_API="http://127.0.0.1:8019",
        ALLOWED_ORIGINS="http://127.0.0.1:5179,http://127.0.0.1:8019",
        PYTHONDONTWRITEBYTECODE="1",
        NEWS_FEED_URL="",
        COMPASS_LOCAL_PAPERS=os.environ.get("COMPASS_LOCAL_PAPERS", "D:/FYP/Data"),
        FILE_STORAGE_DIR=str(ROOT / "backend/storage/files"),
        DELETION_LEDGER_COPY=str(ROOT / "backend/storage/deletion-ledger.jsonl"),
    )
    for port in (8019, 5179):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    if not (ROOT / "backend/storage/pilot-accounts.txt").exists():
        subprocess.run(
            [sys.executable, "-m", "scripts.pilot_setup"], cwd=ROOT / "backend", env=env, check=True
        )
    subprocess.run(
        [sys.executable, "-m", "scripts.catalogue"], cwd=ROOT / "backend", env=env, check=True
    )
    Path(env["FILE_STORAGE_DIR"]).mkdir(
        parents=True, exist_ok=True, mode=0o700 if os.name != "nt" else 0o777
    )
    processes = []
    try:
        for folder, command in [
            (
                "backend",
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8019",
                ],
            ),
            ("backend", [sys.executable, "-m", "app.worker"]),
            (
                "frontend",
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5179",
                    "--strictPort",
                ],
            ),
        ]:
            if folder == "frontend":
                for _ in range(180):
                    with socket.socket() as probe:
                        if probe.connect_ex(("127.0.0.1", 8019)) == 0:
                            break
                    if processes[0].poll() is not None:
                        raise SystemExit("Pilot API failed to start")
                    time.sleep(0.5)
                else:
                    raise SystemExit("Pilot API startup timed out")
            processes.append(subprocess.Popen(command, cwd=ROOT / folder, env=env))
        print(
            "Open http://127.0.0.1:5179/practice/pilot after API startup. Ctrl+C stops the pilot.",
            flush=True,
        )
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise SystemExit("One service exited. Check its log above.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait()


if __name__ == "__main__":
    main()
