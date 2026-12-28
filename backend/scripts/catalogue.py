"""Import reference links and question outlines once, preserving subsequent editorial changes."""

import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote_plus

from bson import ObjectId

from app.config import get_settings
from app.db import get_db
from app.repositories.catalogue_counts import refresh
from app.services.clock import utc_now
from scripts.pilot_setup import URI

DATA = Path(__file__).resolve().parents[2] / "data/catalogue"


def rows(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def oid(key):
    return ObjectId(hashlib.sha256(("css-catalogue-v1/" + key).encode()).digest()[:12])


def outline(row):
    if row["status"] != "OFFICIAL_VERIFIED":
        return []
    pairs = [
        (r["question_no"], r["app_topic_code"], r["topic_label_own_words"])
        for r in rows("topic_mapping")
        if r["paper_key"] == row["paper_key"] and r["paper_status"] == "OFFICIAL_VERIFIED"
    ]
    # Same section headings checked against the three earlier English papers.
    if not pairs and row["subject_code"] == "ENG-PC" and row["year"] in {"2023", "2024", "2025"}:
        pairs = [
            (str(i), "PC-0" + n, t)
            for i, (n, t) in enumerate(
                zip(
                    "125354",
                    [
                        "Precis",
                        "Comprehension",
                        "Sentence correction",
                        "Grammar",
                        "Word pairs",
                        "Translation",
                    ],
                    strict=True,
                ),
                2,
            )
        ]
    return pairs


# Suggested shelves for syllabus entries without explicit topic codes.
SHELVES = {
    "ENG-PC": [(".*", "03")],
    "GSA": [
        ("life|animal|brain|food", "02"),
        ("geography|environment", "03"),
        ("information|telecomm", "06"),
        ("reasoning|mental ability", "05"),
        (".*", "01"),
    ],
    "ISL": [
        ("econom|muashi", "04"),
        ("seerat|kamil", "02"),
        ("law|constitution|haqooq|justice", "03"),
        ("quran|worship|introduction|understanding|meaning", "01"),
        (".*", "05"),
    ],
    "CA": [
        ("econom", "04"),
        ("organization", "03"),
        ("foreign|world affairs|eating grass", "02"),
        ("pakistan|government", "01"),
        (".*", "05"),
    ],
    "PA": [
        ("energy|powering", "06"),
        ("law|federal|courts|democra|politic", "03"),
        ("india|kashmir|deadly|frontline", "04"),
        ("history|south asia", "01"),
        (".*", "02"),
    ],
}


def book_topics(r):
    if r["topics_covered"].startswith("PA-01 to PA-05"):
        return [f"PA-0{i}" for i in range(1, 6)]
    tags = re.findall(r"[A-Z]+-\d\d", r["topics_covered"])
    if tags:
        return tags
    subject = r["subject_code"]
    suffix = next(n for regex, n in SHELVES[subject] if re.search(regex, r["title"], re.I))
    return [subject.removeprefix("ENG-") + "-" + suffix]


def describe_change(collection, key, existing, proposed, *, eligible=False):
    """Describe only fields managed by this importer. A difference never authorises overwrite."""
    moving = {"access_date", "updated_at", "published_at", "reviewer_id", "updated_by"}
    old = existing or {}
    fields = {name: {"before": old.get(name), "after": value}
              for name, value in proposed.items()
              if name not in moving and (name not in old or old[name] != value)}
    if not existing:
        action = "insert"
    elif not fields:
        action = "unchanged"
    elif eligible:
        action = "fill_missing"
    else:
        action = "preserve_conflict"
    return {"collection": collection, "key": key, "action": action, "fields": fields}


def populate(db, *, preview=False):
    changes = []

    def insert(collection, key, query, doc):
        if preview:
            changes.append(describe_change(collection.name, key, collection.find_one(query), doc))
        else:
            collection.update_one(query, {"$setOnInsert": doc}, upsert=True)

    now = utc_now()
    subjects = {s["code"]: s["_id"] for s in db.subjects.find()}
    topics = {t["code"]: t for t in db.topics.find()}

    def add(key, kind, title, tags, publisher, url, body=None, source_url=None, **extra):
        ids = [topics[t]["_id"] for t in dict.fromkeys(tags)]
        subject = topics[tags[0]]["subject_id"]
        assert all(topics[t]["subject_id"] == subject for t in tags)
        assert url.startswith("https://") and len(title) <= 200
        source = oid("source/" + key)
        sk = {
            "PAPER": "OFFICIAL_PAPER" if extra.get("paper_tags") else "TEAM_AUTHORED",
            "ARTICLE": "NEWS",
        }.get(kind, kind)
        insert(db.sources, "source/" + key, {"_id": source}, dict(
            title=title, publisher=publisher, url=source_url or url, file_hash=None,
            access_date=now, permission_basis=None, source_kind=sk, reviewer_id=None,
        ))
        doc = dict(
            type=kind,
            title=title,
            subject_id=subject,
            topic_ids=ids,
            source_id=source,
            year=None,
            file_key=None,
            body_markdown=body,
            video_url=None,
            canonical_url=url,
            status="PUBLISHED",
            revision=1,
            reviewer_id=None,
            published_at=now,
            updated_at=now,
            seed_set="catalogue",
            catalogue_reference=True,
        )
        doc.update(extra)
        insert(db.resources, key, {"_id": oid(key)}, doc)

    local = {
        (p["subject"], p["year"]): p
        for p in json.loads((DATA.parent / "paper-candidates.json").read_text())
    }
    for r in rows("past_papers"):
        s, y = r["subject_code"], int(r["year"])
        if s not in subjects:
            continue
        url = r["pdf_url"]
        pairs = outline(r)
        assert bool(pairs) == ((s, y) in local)
        if pairs:
            assert url.endswith(local[s, y]["file"].removeprefix("fpsc_"))
        grouped = {}
        for num, tag, _ in pairs:
            assert topics[tag]["subject_id"] == subjects[s]
            group = grouped.setdefault(int(num.rstrip("abcd")), [])
            if topics[tag]["_id"] not in group:
                group.append(topics[tag]["_id"])
        mapped = [{"number": n, "topics": ids} for n, ids in grouped.items()]
        tags = [t for _, t, _ in pairs]
        if not tags:
            tags = [t for t, topic in topics.items() if topic["subject_id"] == subjects[s]]
        if mapped:
            insert(db.paper_inventory, r["paper_key"],
                   {"subject_id": subjects[s], "year": y},
                   dict(status="RECORDED", expected_questions=len(mapped), updated_at=now,
                        reason=None, updated_by=None))
        prior = db.resources.find_one(
            {"subject_id": subjects[s], "year": y, "type": "PAPER", "seed_set": "real"}
        )
        if prior:
            updates = {"paper_tags": mapped}
            if not prior.get("canonical_url"):
                updates.update(canonical_url=url, title=f"{r['subject']} {y} (external archive)")
            eligible = (prior.get("revision") == 3 and prior.get("status") == "PUBLISHED"
                        and "paper_tags" not in prior and not prior.get("reviewer_id")
                        and not prior.get("updated_by") and not prior.get("approved_by"))
            if preview:
                changes.append(describe_change("resources", r["paper_key"], prior, updates,
                                               eligible=eligible))
            elif eligible:
                # Compare all relevant fields again at write time, including editorial ownership.
                db.resources.update_one(
                    {"_id": prior["_id"], "revision": 3, "status": "PUBLISHED",
                     "paper_tags": {"$exists": False}, "reviewer_id": None,
                     "updated_by": None, "approved_by": None, "title": prior.get("title"),
                     "canonical_url": prior.get("canonical_url")}, {"$set": updates})
            continue
        label = "FPSC" if mapped else "External archive"
        body = (
            "## Question guide\n\n" + "\n".join(f"- Q{num} · {t}" for num, _, t in pairs)
            if mapped
            else (
                "This document has not been checked against an FPSC original. "
                "If the PDF is unavailable, try the source archive. "
                "Topic filters include this whole paper."
            )
        )
        add(
            r["paper_key"],
            "PAPER",
            f"{r['subject']} {y} ({label})",
            tags,
            "FPSC" if mapped else "Central Superior Services (unverified)",
            url,
            body,
            r["listing_url"],
            year=y,
            paper_tags=mapped,
        )
    linked = set()
    for r in rows("books"):
        if r["subject_code"] not in subjects:
            continue
        syllabus = r["category"] == "FPSC_RECOMMENDED"
        url = r["access_link"]
        linked.add(url)
        author = r["author"]
        access = (
            "https://search.worldcat.org/search?q=" + quote_plus(r["title"] + " " + author)
            if syllabus
            else url
        )
        body = f"By {author}\n\n" + r["reason"]
        if syllabus:
            body += "\n\nCheck your library for availability. The source page links to the FPSC syllabus."
        else:
            body += "\n\n" + r["publisher"] + " · " + r["edition_year"]
        add(
            r["book_key"],
            "BOOK",
            r["title"],
            book_topics(r),
            "FPSC suggested reading" if syllabus else r["publisher"],
            access,
            body,
            url,
            author=author,
        )
    for r in rows("study_resources"):
        if r["url"] not in linked:
            kind = "ARTICLE" if "owl.purdue.edu" in r["url"] else r["type"]
            add(
                r["resource_key"],
                kind,
                r["title"],
                r["app_topics"].split(";"),
                r["publisher"],
                r["url"],
                r["notes"] or None,
            )
    for r in rows("videos"):
        url = "https://www.youtube.com/watch?v=" + r["id"]
        add(
            "youtube/" + r["id"],
            "VIDEO",
            r["title"],
            r["topic"].split(";"),
            r["channel"],
            url,
            channel=r["channel"],
            video_url=url,
        )
    if preview:
        return changes
    for sub in subjects.values():
        refresh(sub, [t["_id"] for t in topics.values() if t["subject_id"] == sub])
    print(
        "Study catalogue",
        list(db.resources.aggregate([{"$group": {"_id": "$type", "count": {"$sum": 1}}}])),
    )


if __name__ == "__main__":
    import sys
    if get_settings().mongodb_uri != URI:
        raise SystemExit("Only the local pilot may be updated.")
    if "--preview" in sys.argv:
        from collections import Counter
        changes = populate(get_db(), preview=True)
        print(json.dumps({"summary": Counter(row["action"] for row in changes),
                          "changes": [row for row in changes if row["action"] != "unchanged"]},
                         indent=2, default=str, ensure_ascii=False))
    else:
        populate(get_db())
