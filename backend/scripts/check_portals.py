"""Read-only smoke test via the local Vite proxy. Does not submit attempts or edit content."""

import os
import hashlib
import http.cookiejar
import json
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

accounts = Path("../runtime/qa/storage/pilot-accounts.txt" if os.getenv("ASPIRANT_ISOLATED") == "1"
                else "storage/pilot-accounts.txt")
origin = "http://127.0.0.1:5196" if os.getenv("ASPIRANT_ISOLATED") == "1" else "http://127.0.0.1:5189"


class Session:
    def __init__(self, line):
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        self.token = ""
        email, password = line.split()
        self.token = self.call("/auth/login", "POST", dict(email=email, password=password))[
            "csrf_token"
        ]

    def call(self, path, method="GET", data=None):
        req = urllib.request.Request(
            origin + "/api/v1" + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers={
                "Origin": origin,
                "Content-Type": "application/json",
                "X-CSRF-Token": self.token,
            },
            method=method,
        )
        try:
            with self.opener.open(req, timeout=90) as r:
                return r.read() if path.endswith("local-paper") or path.startswith("/reading-files/") else json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{path} returned {e.code}") from None


a, b = accounts.read_text().splitlines()
s = Session(a)
r = Session(b)


errors = []


def check(session, path):
    try:
        return session.call(path)
    except RuntimeError as e:
        errors.append(str(e))
        return {}


def pages(session, path):
    for i in range(1, 101):
        sep = "&" if "?" in path else "?"
        data = check(session, f"{path}{sep}page_size=50&page={i}")
        yield from data.get("items", [])
        if data.get("total", 0) <= 50 * i:
            break


def material(m):
    id = m["id"]
    student = check(s, "/materials/" + id)
    admin = check(r, "/admin/materials/" + id)
    if not student or not admin:
        return
    assert student["title"] == admin["title"] == m["title"]
    if student["local_pdf"]:
        pdf = check(s, "/materials/" + id + "/local-paper")
        if not pdf or not pdf.startswith(b"%PDF-"):
            errors.append("Missing PDF " + id)
        else:
            local.append(id)
    if m["type"] == "VIDEO":
        if not check(s, "/lectures/" + id).get("youtube_video_id"):
            errors.append("Invalid lecture ID " + id)
        check(s, "/lectures/" + id + "/related")
    if m["type"] in ("PAPER", "BOOK", "ARTICLE") and not student["canonical_url"]:
        errors.append("Missing target " + id)


local = []
for path in [
    "/me",
    "/me/subject-progress",
    "/me/recommendations",
    "/me/recommendations/records",
    "/me/next-action",
    "/current-affairs",
    "/topics",
    "/me/bookmarks",
    "/practice/inventory",
    "/me/attempts",
    "/practice/writing",
    "/me/analytics",
    "/materials?type=BOOK&q=Murphy",
]:
    check(s, path)
for path in [
    "/admin/current-affairs/source",
    "/admin/current-affairs",
    "/answer-reviews",
    "/admin/analytics",
    "/admin/catalogue/sources",
    "/admin/materials",
    "/admin/questions/templates",
    "/admin/questions",
    "/admin/rubrics",
    "/admin/sources",
    "/admin/users",
]:
    check(r, path)
print("Page checks", errors, flush=True)
for sub in s.call("/subjects")["items"]:
    sid = sub["id"]
    check(r, "/admin/paper-inventory/" + sid)
    trend = check(s, "/topics/trends?subject_id=" + sid)
    print(
        sub["code"],
        "questions",
        trend.get("questions_counted"),
        "lectures",
        check(s, "/lectures?subject_id=" + sid).get("total"),
        flush=True,
    )
    for kind in ["BOOK", "PAPER", "VIDEO", "NOTE", "ARTICLE"]:
        check(s, "/materials?type=" + kind + "&subject_id=" + sid)
for topic in s.call("/topics")["items"]:
    check(s, "/materials?topic_id=" + topic["id"])
cards = list(pages(s, "/materials"))
print(Counter(m["type"] for m in cards), flush=True)
assert len(cards) == len({m["id"] for m in cards})
assert sum(m["type"] == "PAPER" for m in cards) == len(
    {(m["subject_id"], m["year"]) for m in cards if m["type"] == "PAPER"}
)
with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(material, cards))
    for path in ["/admin/questions", "/admin/rubrics"]:
        records = list(pages(r, path))
        print(path, len(records), flush=True)
        list(
            pool.map(
                lambda record, path=path: check(
                    r, path + "/" + (record.get("version_id") or record["id"])
                ),
                records,
            )
        )
manifest = json.loads(Path("../data/catalogue/reading-files.json").read_text(encoding="utf8"))
keys = check(s, "/reading-files") or []
for key in keys:
    data = check(s, "/reading-files/" + key)
    if not data or not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != manifest[key]["sha256"]:
        errors.append("Invalid reference file " + key)
print("Reading files verified", len(keys), sorted(keys))
print("PDFs opened", len(local), "Failures", len(errors), errors[:12])
if errors:
    raise SystemExit(1)
