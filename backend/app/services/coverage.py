import json
from pathlib import Path

from app.config import get_settings
from app.repositories import coverage, subjects


def inventory() -> dict:
    manifest = Path(__file__).resolve().parents[3] / "data" / "paper-candidates.json"
    candidates = json.loads(manifest.read_text(encoding="utf8")) if manifest.exists() else []
    materials, bank = coverage.published()
    by_version = {q["_id"]: q for q in bank if q.get("practice_only")}
    rows = []
    choices = []
    for sub in subjects.find_all_ordered():
        sid = sub["_id"]
        m = [r for r in materials if r["subject_id"] == sid]
        q = [r for r in bank if r["subject_id"] == sid]
        years = sorted(
            {r["year"] for r in m if r["type"] == "PAPER" and isinstance(r.get("year"), int)}
        )
        rows.append(
            dict(
                candidate_years=sorted(
                    {r["year"] for r in candidates if r["subject"] == sub["code"]}
                ),
                subject=sub["name"],
                code=sub["code"],
                years=years,
                missing=sorted(set(range(2016, 2027)) - set(years)),
                notes=sum(r["type"] == "NOTE" and r.get("seed_set") != "pilot" for r in m),
                exercises=sum(r.get("seed_set") == "pilot" for r in m),
                mcqs=sum(r["type"] == "MCQ" for r in q),
                writing=sum(bool(r.get("practice_only")) for r in q),
                pilot=sum(r.get("seed_set") == "pilot" for r in q),
            )
        )
        for r in q:
            if r.get("seed_set") != "pilot" or not r.get("pilot_title"):
                continue
            original = by_version.get(r.get("journal_version_id"), {}).get("based_on", {})
            choices.append(
                dict(
                    subject_id=str(sid),
                    subject=sub["name"],
                    question_id=str(r["question_id"]),
                    title=r["pilot_title"],
                    kind=r["type"],
                    year=original.get("year"),
                    number=original.get("question_no"),
                )
            )
    return dict(subjects=rows, choices=choices, model_enabled=get_settings().semantic_model_enabled)
