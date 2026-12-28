"""Exercise the portable seed without a pilot or a source database."""

from bson import json_util

from app.schemas.trends import TrendQuery
from app.services import trends
from scripts.catalogue import DATA, populate


def test_catalogue_is_repeatable_and_trends_exclude_unverified(db):
    initial = json_util.loads((DATA / "base.json").read_text(encoding="utf8"))
    for name, docs in initial.items():
        db[name].delete_many({})
        db[name].insert_many(docs)
    db.paper_inventory.delete_many({})
    before = db.resources.count_documents({})
    preview = populate(db, preview=True)
    assert any(row["action"] == "insert" for row in preview)
    assert db.resources.count_documents({}) == before
    assert db.paper_inventory.count_documents({}) == 0
    populate(db)
    db.resources.update_one({"type": "BOOK"}, {"$set": {"title": "Edited title"}})
    preview = populate(db, preview=True)
    assert any(row["action"] == "preserve_conflict" and
               row["fields"].get("title", {}).get("before") == "Edited title" for row in preview)
    populate(db)
    assert db.resources.count_documents({"title": "Edited title"}) == 1
    for kind, count in [("PAPER", 62), ("VIDEO", 23), ("BOOK", 116), ("ARTICLE", 18)]:
        assert db.resources.count_documents({"type": kind}) == count
    total = 0
    for sub in initial["subjects"]:
        sid = sub["_id"]
        out = trends.build(TrendQuery(subject_id=str(sid)))
        total += out.questions_counted
        assert min(out.paper_years) >= 2023
        assert trends.build(TrendQuery(subject_id=str(sid), to_year=2022)).questions_counted == 0
        years = [r["year"] for r in db.resources.find({"type": "PAPER", "subject_id": sid})]
        assert len(set(years)) == len(years)
        assert set(range(2017, 2027)).issubset(years)
    assert total == 169
