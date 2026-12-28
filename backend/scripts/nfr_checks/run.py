"""A1.21: run the API and the worker on a throwaway database and time them (NFR-01 to 03),
then scan their logs for the private values the run used (NFR-14).

Run in backend/, with the semantic group (the worker marks written answers):

    MONGODB_URI=mongodb://localhost:27017/css_compass_nfr_scratch \
      uv run --group semantic python -m scripts.nfr_checks.run --out ../nfr-run

Safe by design: the database name must end in `_scratch` and the database must be empty; the
host must be this machine; the output folder must not exist; the database is dropped at the end
unless `--keep`. `--during-indexing` times only the MCQ check, started while the worker is
still building search data (A1.22: indexing must not hold up marking). Content is the
placeholder fixtures plus generated "[Synthetic load]" notes and MCQs. Accounts are made up
(`@example.test`) with passwords made for this run. The model is loaded offline
(`HF_HUB_OFFLINE=1`): nothing is downloaded. Writes results.json and report.md.
"""

import argparse
import json
import os
import platform
import random
import secrets
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from bson import ObjectId
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri

from scripts.nfr_checks import fixtures, logscan, stats

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
API = "/api/v1"
ORIGIN = "http://localhost:5173"
CLIENTS = 10
LIST_REQUESTS = 500
ATTEMPTS = 50
POLL_SECONDS = 0.1
RESULT_TIMEOUT = 300.0
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class RunRefusedError(Exception):
    """A guard failed before anything was written."""


# ---- guards ---------------------------------------------------------------------------------


def check_target(uri: str, out: Path) -> str:
    parsed = parse_uri(uri)
    name = parsed.get("database") or ""
    if not name.endswith("_scratch"):
        raise RunRefusedError("MONGODB_URI must name a database ending in _scratch")
    if any(host not in LOCAL_HOSTS for host, _ in parsed["nodelist"]):
        raise RunRefusedError("MongoDB must be on this machine")
    if out.exists():
        raise RunRefusedError(f"{out} already exists; choose a new folder")
    with MongoClient(uri, serverSelectionTimeoutMS=3000) as client:
        if client[name].list_collection_names():
            raise RunRefusedError(f"database {name} is not empty")
    return name


# ---- processes ------------------------------------------------------------------------------


def _start(args: list[str], env: dict[str, str], log: Path) -> subprocess.Popen:
    handle = log.open("w", encoding="utf-8")
    return subprocess.Popen(
        args, cwd=BACKEND, env=env, stdout=handle, stderr=subprocess.STDOUT, text=True
    )


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _wait_for(check: Callable[[], bool], seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.25)
    raise RuntimeError(f"timed out waiting for {what}")


# ---- HTTP -----------------------------------------------------------------------------------


class Session:
    """One signed-in browser: its cookie, CSRF token and a timer for every call."""

    def __init__(self, base: str, email: str, password: str) -> None:
        self.http = httpx.Client(base_url=base + API, headers={"Origin": ORIGIN}, timeout=60)
        response = self.http.post("/auth/login", json={"email": email, "password": password})
        response.raise_for_status()
        self.cookie = self.http.cookies.get("session") or ""
        self.csrf = self.http.get("/auth/csrf").json()["csrf_token"]
        self.http.headers["X-CSRF-Token"] = self.csrf

    def timed(self, method: str, path: str, **kwargs: Any) -> tuple[httpx.Response, float]:
        started = time.perf_counter()
        response = self.http.request(method, path, **kwargs)
        return response, time.perf_counter() - started


def _check(response: httpx.Response) -> httpx.Response:
    """raise_for_status, with the API's error body in the message."""
    if response.is_error:
        raise RuntimeError(
            f"{response.request.method} {response.request.url.path}: "
            f"{response.status_code} {response.text[:300]}"
        )
    return response


def register(base: str, email: str, password: str, name: str) -> None:
    with httpx.Client(base_url=base + API, headers={"Origin": ORIGIN}, timeout=60) as http:
        body = {"email": email, "password": password, "name": name}
        http.post("/auth/register", json=body).raise_for_status()


# ---- NFR-01: list and search ----------------------------------------------------------------


def run_lists(sessions: list[Session], subject_ids: list[str], seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    plan: list[tuple[str, dict[str, Any]]] = []
    for number in range(LIST_REQUESTS):
        params: dict[str, Any] = {"page": rng.randint(1, 3), "page_size": 20}
        if number % 2:
            params["q"] = rng.choice(fixtures.SEARCH_TERMS)
            kind = "search"
        else:
            kind = "list"
        if rng.random() < 0.5:
            params["subject_id"] = rng.choice(subject_ids)
        if kind == "list" and rng.random() < 0.3:
            params["type"] = "NOTE"
        plan.append((kind, params))
    timings: dict[str, list[float]] = {"list": [], "search": []}
    failures: list[int] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        session = sessions[index]
        for kind, params in plan[index::CLIENTS]:
            response, seconds = session.timed("GET", "/materials", params=params)
            with lock:
                if response.status_code == 200:
                    timings[kind].append(seconds)
                else:
                    failures.append(response.status_code)

    with ThreadPoolExecutor(CLIENTS) as pool:
        list(pool.map(worker, range(CLIENTS)))
    every = timings["list"] + timings["search"]
    return {
        "requests": LIST_REQUESTS,
        "clients": CLIENTS,
        "mix": {k: len(v) for k, v in timings.items()},
        "failures": failures,
        "all": stats.summary(every),
        "list": stats.summary(timings["list"]),
        "search": stats.summary(timings["search"]),
        "target_p95_seconds": 2.0,
    }


# ---- NFR-02 and NFR-03: attempts ------------------------------------------------------------


def _poll_results(session: Session, attempt_id: str, done: set[str]) -> float:
    started = time.perf_counter()
    while time.perf_counter() - started < RESULT_TIMEOUT:
        body = session.http.get(f"/attempts/{attempt_id}/results").json()
        if body.get("status") in done:
            return time.perf_counter() - started
        time.sleep(POLL_SECONDS)
    raise RuntimeError(f"attempt {attempt_id} was not marked within {RESULT_TIMEOUT} s")


def run_mcq(sessions: list[Session], subject_id: str, question_ids: list[str]) -> dict[str, Any]:
    """NFR-02: 50 submissions of 30 MCQs, 10 clients, 5 each, timed to a COMPLETED result."""
    submit: list[float] = []
    to_result: list[float] = []
    attempt_ids: list[str] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        session = sessions[index]
        rng = random.Random(index)
        for _ in range(ATTEMPTS // CLIENTS):
            body = {"mode": "QUESTION_BANK", "subject_id": subject_id, "question_ids": question_ids}
            started = session.http.post("/attempts", json=body)
            _check(started)
            attempt = started.json()
            revision = attempt["revision"]
            for question in attempt["questions"]:
                answer = {
                    "selected_option_id": rng.choice(question["options"])["id"],
                    "expected_revision": revision,
                }
                path = f"/attempts/{attempt['id']}/responses/{question['question_id']}"
                saved = session.http.put(path, json=answer)
                _check(saved)
                revision = saved.json()["revision"]
            response, ack = session.timed("POST", f"/attempts/{attempt['id']}/submit")
            _check(response)
            wait = _poll_results(session, attempt["id"], {"COMPLETED"})
            with lock:
                submit.append(ack)
                to_result.append(ack + wait)
                attempt_ids.append(attempt["id"])

    with ThreadPoolExecutor(CLIENTS) as pool:
        list(pool.map(worker, range(CLIENTS)))
    return {
        "submissions": len(attempt_ids),
        "questions_per_attempt": len(question_ids),
        "clients": CLIENTS,
        "submit_ack": stats.summary(submit),
        "submit_to_completed_result": stats.summary(to_result),
        "target_p95_seconds": 3.0,
        "attempt_ids": attempt_ids,
    }


def run_writing(
    sessions: list[Session], questions: list[dict[str, Any]], marker: str, seed: int
) -> dict[str, Any]:
    """NFR-03: 50 written answers (150 to 590 words), 10 clients, 5 each."""
    submit: list[float] = []
    attempt_ids: list[str] = []
    words: list[int] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        session = sessions[index]
        rng = random.Random(seed + index)
        for turn in range(ATTEMPTS // CLIENTS):
            question = questions[(index + turn) % len(questions)]
            body = {
                "mode": "QUESTION_BANK",
                "subject_id": question["subject_id"],
                "question_ids": [question["question_id"]],
            }
            started = session.http.post("/attempts", json=body)
            _check(started)
            attempt = started.json()
            size = rng.randint(150, 590)
            text = fixtures.writing_answer(rng, size, marker, question["model_answer"])
            path = f"/attempts/{attempt['id']}/responses/{question['question_id']}"
            saved = session.http.put(
                path, json={"answer_text": text, "expected_revision": attempt["revision"]}
            )
            _check(saved)
            response, ack = session.timed("POST", f"/attempts/{attempt['id']}/submit")
            _check(response)
            with lock:
                submit.append(ack)
                attempt_ids.append(attempt["id"])
                words.append(len(text.split()))

    with ThreadPoolExecutor(CLIENTS) as pool:
        list(pool.map(worker, range(CLIENTS)))
    return {
        "submissions": len(attempt_ids),
        "clients": CLIENTS,
        "answer_words": stats.summary([float(w) for w in words]),
        "submit_ack": stats.summary(submit),
        "target_ack_p95_seconds": 2.0,
        "target_compute_p90_seconds": 30.0,
        "attempt_ids": attempt_ids,
    }


def server_timings(db: Any, attempt_ids: list[str]) -> dict[str, Any]:
    """From the stored times: queue wait = marking start - submit; compute = commit - start.

    Marking start is the `created_at` of evaluation revision 1, set when the worker begins
    marking a claimed attempt; commit is the attempt's `evaluated_at`.
    """
    waits: list[float] = []
    computes: list[float] = []
    statuses: dict[str, int] = {}
    item_statuses: dict[str, int] = {}
    for attempt_id in attempt_ids:
        attempt = db.attempts.find_one({"_id": ObjectId(attempt_id)})
        evaluation = db.evaluations.find_one({"attempt_id": attempt["_id"], "revision": 1})
        statuses[attempt["status"]] = statuses.get(attempt["status"], 0) + 1
        if evaluation is None or attempt.get("evaluated_at") is None:
            continue
        for item in evaluation["result_items"]:
            key = str(item.get("item_status") or item.get("status"))
            item_statuses[key] = item_statuses.get(key, 0) + 1
        waits.append((evaluation["created_at"] - attempt["submitted_at"]).total_seconds())
        computes.append((attempt["evaluated_at"] - evaluation["created_at"]).total_seconds())
    return {
        "attempt_status": statuses,
        "item_status": item_statuses,
        "queue_wait": stats.summary(waits),
        "compute": stats.summary(computes),
    }


# ---- run ------------------------------------------------------------------------------------


def _hardware() -> dict[str, str]:
    def sysctl(name: str) -> str:
        try:
            return subprocess.run(
                ["sysctl", "-n", name], capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return "unknown"

    memory = sysctl("hw.memsize")
    return {
        "machine": platform.machine(),
        "cpu": sysctl("machdep.cpu.brand_string"),
        "cores": sysctl("hw.ncpu"),
        "memory_gb": str(round(int(memory) / 2**30, 1)) if memory.isdigit() else memory,
        "os": f"{platform.system()} {platform.mac_ver()[0] or platform.release()}",
        "python": platform.python_version(),
        "load_average_at_start": " ".join(f"{x:.2f}" for x in os.getloadavg()),
        "note": "API, worker, MongoDB and the load clients all ran on this one machine.",
    }


def _data_size(db: Any) -> dict[str, int]:
    return {
        "published_resources": db.resources.count_documents({"status": "PUBLISHED"}),
        "published_questions": db.question_versions.count_documents({"status": "PUBLISHED"}),
        "subjects": db.subjects.count_documents({}),
        "users": db.users.count_documents({}),
        "resource_chunks": db.resource_chunks.count_documents({}),
    }


def _env(uri: str, **extra: str) -> dict[str, str]:
    env = {**os.environ, "MONGODB_URI": uri, "PYTHONUNBUFFERED": "1", **extra}
    env.pop("NEWS_FEED_URL", None)  # never fetch a feed during the run
    return env


def _privacy_probes(base: str, email: str, wrong_password: str, fake_cookie: str) -> None:
    """Requests that carry private values in places a careless log would print."""
    with httpx.Client(base_url=base + API, headers={"Origin": ORIGIN}, timeout=30) as http:
        http.post("/auth/login", json={"email": email, "password": wrong_password})
        http.post("/auth/register", json={"email": "bad", "password": wrong_password, "name": "x"})
        http.get("/me", cookies={"session": fake_cookie})


def run(args: argparse.Namespace) -> dict[str, Any]:
    uri = os.environ.get("MONGODB_URI", "")
    name = check_target(uri, args.out)
    args.out.mkdir(parents=True)
    seeded: dict[str, str] = {}  # private value -> label, for the log scan
    seed_password = secrets.token_urlsafe(18)
    seeded[seed_password] = "password"
    built = fixtures.build(REPO / "data" / "fixtures", args.out / "fixtures", args.notes)
    seed_log = args.out / "seed.log"
    with seed_log.open("w", encoding="utf-8") as handle:
        subprocess.run(
            [sys.executable, "-m", "scripts.seed", "--fixtures", str(args.out / "fixtures"),
             "--publish"],
            cwd=BACKEND, env=_env(uri, SEED_PASSWORD=seed_password), stdout=handle,
            stderr=subprocess.STDOUT, check=True,
        )  # fmt: skip
    base = f"http://127.0.0.1:{args.port}"
    api = _start(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(args.port),
         "--log-level", "info"],
        _env(uri), args.out / "api.log",
    )  # fmt: skip
    worker_log = args.out / "worker.log"
    worker = _start(
        [sys.executable, "-m", "app.worker"],
        _env(uri, SEMANTIC_MODEL_ENABLED="true", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"),
        worker_log,
    )
    client = MongoClient(uri)
    db = client[name]
    try:
        _wait_for(lambda: _ready(base), 60, "the API")
        _wait_for(lambda: "feedback models" in worker_log.read_text(), 180, "the worker models")
        models = "loaded" if "models loaded" in worker_log.read_text() else "unavailable"
        # Normally wait until the worker has finished building search data (it logs one line
        # when done), so its model work does not compete with the timings (run 3). A1.22 times
        # marking during indexing on purpose.
        if not args.during_indexing:
            _wait_for(lambda: "Search data:" in worker_log.read_text(), 900, "search data")
            time.sleep(5)
        students = []
        for number in range(CLIENTS):
            email = f"load{number:02d}.{secrets.token_hex(3)}@example.test"
            password = secrets.token_urlsafe(16)
            register(base, email, password, f"Load student {number:02d}")
            seeded[password] = "password"
            seeded[email] = "email"
            students.append((email, password))
        sessions = [Session(base, email, password) for email, password in students]
        for session in sessions:
            seeded[session.cookie] = "session token"
            seeded[session.csrf] = "csrf token"
        subject_ids = [str(s["_id"]) for s in db.subjects.find({}, {"_id": 1})]
        gsa = db.subjects.find_one({"code": fixtures.LOAD_SUBJECT})
        mcq_ids = [
            str(v["question_id"])
            for v in db.question_versions.find(
                {"status": "PUBLISHED", "prompt": {"$regex": r"^\[Synthetic load\]"}}
            ).sort("question_id", 1)
        ]
        written = []
        # Only questions that accept 600 words (the load copy raises the placeholder ones).
        query = {"status": "PUBLISHED", "type": "DESCRIPTIVE", "word_limit": {"$gte": 600}}
        for version in db.question_versions.find(query):
            rubric = db.rubric_versions.find_one({"_id": version.get("rubric_version_id")})
            if rubric and rubric.get("status") == "PUBLISHED":
                written.append(
                    {
                        "question_id": str(version["question_id"]),
                        "subject_id": str(version["subject_id"]),
                        "model_answer": rubric.get("model_answer") or "",
                    }
                )
        if not written:
            raise RuntimeError("no published DESCRIPTIVE question with a 600-word limit")
        marker = "ANS" + secrets.token_hex(8)
        seeded[marker] = "answer text"
        results: dict[str, Any] = {
            "database": name,
            "hardware": _hardware(),
            "data": {**_data_size(db), "generated": built},
            "worker_models": models,
            "worker_poll_seconds": 2.0,
        }
        if args.during_indexing:
            return _mcq_during_indexing(results, sessions, str(gsa["_id"]), mcq_ids, db, worker_log)
        results["nfr01_list_search"] = run_lists(sessions, subject_ids, seed=1)
        results["nfr02_mcq"] = run_mcq(sessions, str(gsa["_id"]), mcq_ids)
        results["nfr02_mcq"]["server"] = server_timings(db, results["nfr02_mcq"]["attempt_ids"])
        writing = run_writing(sessions, written, marker, seed=7)
        for attempt_id in writing["attempt_ids"]:
            _wait_for(
                lambda a=attempt_id: (
                    (db.attempts.find_one({"_id": ObjectId(a)}) or {}).get("evaluated_at")
                    is not None
                ),
                RESULT_TIMEOUT,
                f"attempt {attempt_id}",
            )
        writing["server"] = server_timings(db, writing["attempt_ids"])
        results["nfr03_writing"] = writing
        # A sample answer sentence (not the marker) must not reach the logs either.
        sample = db.attempts.find_one({"_id": ObjectId(writing["attempt_ids"][0])})
        answer = next(r["answer_text"] for r in sample["responses"] if r.get("answer_text"))
        seeded[" ".join(answer.split()[1:13])] = "answer text"
        wrong = secrets.token_urlsafe(16)
        fake = secrets.token_urlsafe(32)
        seeded[wrong] = "password"
        seeded[fake] = "session token"
        _privacy_probes(base, students[0][0], wrong, fake)
        results["hardware"]["load_average_at_end"] = " ".join(f"{x:.2f}" for x in os.getloadavg())
        for session in sessions:
            session.http.close()
    finally:
        _stop(worker)
        _stop(api)
        if not args.keep:
            client.drop_database(name)
        client.close()
    logs = {p.name: p.read_text(encoding="utf-8") for p in (args.out / "api.log", worker_log)}
    findings = logscan.scan(logs, seeded)
    labels = sorted(set(seeded.values()))
    results["nfr14_logs"] = {
        "logs": {k: len(v.splitlines()) for k, v in logs.items()},
        "seeded_values": {label: list(seeded.values()).count(label) for label in labels},
        "findings": [f.__dict__ for f in findings],
        "not_scanned": "seed.log: the seed command prints the demo password by design",
    }
    for key in ("nfr02_mcq", "nfr03_writing"):
        results[key].pop("attempt_ids")
    return results


def _mcq_during_indexing(
    results: dict[str, Any],
    sessions: list[Session],
    subject_id: str,
    mcq_ids: list[str],
    db: Any,
    worker_log: Path,
) -> dict[str, Any]:
    """A1.22: the NFR-02 check while search data is still being built, then wait for it to end."""
    started = time.monotonic()
    indexing_at_start = "Search data:" not in worker_log.read_text()
    results["nfr02_mcq"] = run_mcq(sessions, subject_id, mcq_ids)
    results["nfr02_mcq"]["server"] = server_timings(db, results["nfr02_mcq"]["attempt_ids"])
    indexing_at_end = "Search data:" not in worker_log.read_text()
    _wait_for(lambda: "Search data:" in worker_log.read_text(), 900, "search data")
    results["indexing"] = {
        "still_indexing_when_mcq_started": indexing_at_start,
        "still_indexing_when_mcq_ended": indexing_at_end,
        "seconds_from_mcq_start_to_search_data_done": round(time.monotonic() - started, 3),
        "worker_search_lines": [
            line for line in worker_log.read_text().splitlines() if "Search data" in line
        ],
    }
    results["hardware"]["load_average_at_end"] = " ".join(f"{x:.2f}" for x in os.getloadavg())
    results["nfr02_mcq"].pop("attempt_ids")
    for session in sessions:
        session.http.close()
    return results


def _ready(base: str) -> bool:
    try:
        return httpx.get(f"{base}{API}/health/live", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="new folder for the results")
    parser.add_argument("--notes", type=int, default=300, help="synthetic notes to add")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--keep", action="store_true", help="keep the scratch database")
    parser.add_argument(
        "--during-indexing",
        action="store_true",
        help="time only the MCQ check, while the worker is still building search data",
    )
    args = parser.parse_args(argv)
    try:
        results = run(args)
    except RunRefusedError as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 2
    (args.out / "results.json").write_text(json.dumps(results, indent=2, default=str))
    print(json.dumps({k: v for k, v in results.items() if k != "hardware"}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
