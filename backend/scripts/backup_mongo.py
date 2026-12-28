"""MongoDB side of backup and restore: the `mongodump` and `mongorestore` tools.

The tools come from MongoDB's Database Tools (a separate download from the server). Nothing is
installed here. Use a tools release that supports your server: 100.6 and later work with 6.0,
100.10 and later with 8.0. Only one database is ever dumped, and a restore never uses --drop.
"""

import re
import shutil
import subprocess
from urllib.parse import urlsplit

from pymongo.database import Database
from pymongo.uri_parser import parse_uri

from scripts.backup_files import BackupError

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Sessions are not backed up: restoring an old backup must not bring back sign-ins that were
# ended after it was taken, so everyone signs in again after a restore.
EXCLUDED = ("sessions",)
TIMEOUT_SECONDS = 4 * 3600  # the SRS restore limit; a hung tool must not hang a cron job
_DONE = re.compile(r"done dumping \S+?\.(\S+) \((\d+) documents?\)")


def require_local(uri: str) -> None:
    hosts = {host for host, _ in parse_uri(uri)["nodelist"]}
    if not hosts or not hosts <= LOCAL_HOSTS:
        raise BackupError(
            f"Backup and restore only run against a local MongoDB, not {sorted(hosts)}."
        )


def server_uri(uri: str) -> str:
    """The URI without a database name: mongorestore needs that, or it restores nothing."""
    parts = urlsplit(uri)
    return f"{parts.scheme}://{parts.netloc}"


def find_tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise BackupError(
            f"{name} was not found on PATH. Install MongoDB Database Tools "
            "(https://www.mongodb.com/try/download/database-tools; macOS: the "
            "mongodb-database-tools Homebrew formula, Windows: the MSI) and open a new terminal."
        )
    return path


def tool_version(path: str) -> str:
    result = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30)
    return result.stdout.splitlines()[0].strip() if result.stdout else "unknown"


def _run(args: list[str], what: str) -> str:
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise BackupError(f"{what} did not finish in {TIMEOUT_SECONDS // 3600} hours.") from exc
    log = result.stderr + result.stdout
    if result.returncode != 0:
        tail = "\n".join(log.strip().splitlines()[-5:])
        raise BackupError(f"{what} failed (exit code {result.returncode}):\n{tail}")
    return log


def dump_database(uri: str, db_name: str, archive: str) -> dict[str, int]:
    """One database into one gzip archive. Returns documents dumped per collection."""
    args = [
        find_tool("mongodump"),
        f"--uri={server_uri(uri)}",
        f"--db={db_name}",
        f"--archive={archive}",
        "--gzip",
    ]
    args += [f"--excludeCollection={name}" for name in EXCLUDED]
    log = _run(args, "mongodump")
    return {name: int(count) for name, count in _DONE.findall(log)}


def restore_database(uri: str, archive: str, source_db: str, target_db: str) -> None:
    """Into a database that does not exist yet (the caller checked), never with --drop."""
    args = [
        find_tool("mongorestore"),
        f"--uri={server_uri(uri)}",
        f"--archive={archive}",
        "--gzip",
        f"--nsInclude={source_db}.*",
        "--stopOnError",
    ]
    if target_db != source_db:
        args += [f"--nsFrom={source_db}.*", f"--nsTo={target_db}.*"]
    _run(args, "mongorestore")


def count_documents(db: Database) -> dict[str, int]:
    return {name: db[name].count_documents({}) for name in sorted(db.list_collection_names())}
