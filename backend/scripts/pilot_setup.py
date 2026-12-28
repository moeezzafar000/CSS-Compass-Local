"""Create an isolated local rehearsal from the published catalogue. No user data is imported."""

import secrets
from pathlib import Path

from bson import ObjectId, json_util

from app.config import get_settings
from app.db import get_db, indexes
from app.repositories.catalogue_counts import refresh
from app.schemas.rubrics import RubricCreate
from app.services import passwords, rubric_admin_service
from app.services.clock import utc_now
from scripts.pilot_content import COACHING, LESSONS, WRITING

URI = "mongodb://127.0.0.1:27129/css_compass_fyp_local"
READING_PREFIXES = {
    "Nationhood and the Lahore Resolution": "The Lahore Resolution of 1940",
    "Aligarh and political organisation": "Sir Syed Ahmad Khan",
    "Federal and provincial powers": "Who can legislate",
    "Youth and employment": "Employment, participation",
    "Climate risk and sustainable growth": "Water insecurity",
    "CPEC and economic activity": "Regional connectivity",
    "Water stress and provincial relations": "Water insecurity",
    "Regional integration through CPEC": "Regional connectivity",
    "Pakistan and the ECO": "Regional connectivity",
    "Economic stability and growth": "Exchange rates",
}


def main() -> None:
    if get_settings().mongodb_uri != URI:
        raise SystemExit("Use the isolated local pilot URI in the runbook.")
    db = get_db()
    src = json_util.loads(
        (Path(__file__).resolve().parents[2] / "data/catalogue/base.json").read_text(
            encoding="utf-8"
        )
    )
    if db.list_collection_names():
        raise SystemExit("Target already exists. Nothing overwritten.")
    topics = {t["code"]: t for t in src["topics"]}
    subjects = src["subjects"]
    questions = src["question_versions"]
    materials = src["resources"]
    journals = {
        (q["based_on"]["subject_code"], q["based_on"]["year"], q["based_on"]["question_no"]): q
        for q in questions
        if q.get("practice_only")
    }
    if not (len(subjects) == 6 and all((s, y, n) in journals for s, y, n, *_ in COACHING)):
        raise SystemExit("Expected the audited local catalogue. No data copied.")
    now = utc_now()
    sample = ObjectId()
    sources = src["sources"]
    for row in sources + materials + questions:
        for field in ("reviewer_id", "approved_by", "created_by", "updated_by"):
            if field in row:
                row[field] = None
    sources.append(
        dict(
            _id=sample,
            title="Pilot exercises • AI drafts awaiting subject review",
            source_kind="TEAM_AUTHORED",
            publisher="CSS Compass local rehearsal",
            access_date=now,
            url=None,
            permission_basis="Local demonstration only",
            file_hash=None,
            reviewer_id=None,
        )
    )
    rubrics = []
    base = dict(
        status="PUBLISHED",
        seed_set="pilot",
        revision=1,
        updated_at=now,
        source_id=sample,
        expert_checked=False,
    )
    for code, title, objective, idea, example, task, guide in LESSONS:
        topic = topics[code]
        body = (
            f"Local exercise · pending subject review\n\n## Objective\n{objective}\n\n{idea}"
            f"\n\n## Worked example\n{example}\n\n## Try it\n{task}\n\n## Answer guide\n{guide}"
        )
        materials.append(
            dict(
                **base,
                type="NOTE",
                subject_id=topic["subject_id"],
                topic_ids=[topic["_id"]],
                title="Pilot · " + title,
                body_markdown=body,
                year=None,
                file_key=None,
                video_url=None,
                canonical_url=None,
                published_at=now,
                reviewer_id=None,
            )
        )

    def add(subject, topic_ids, kind, prompt, title, model, points, parent=None):
        links = [
            str(r["_id"])
            for r in materials
            if r["type"] == "NOTE" and r["title"].startswith(READING_PREFIXES.get(title, "!!!"))
        ]
        concepts = [
            dict(
                resource_ids=links,
                id=f"c{i}",
                description=label,
                aliases=[claim, alias],
                weight=0.25,
            )
            for i, (label, claim, alias) in enumerate(points, 1)
        ]
        criteria = {
            "PRECIS": ["Fidelity to original", "Concision and title", "Own wording"],
            "ESSAY": ["Thesis and organisation", "Evidence and reasoning", "Language"],
        }.get(kind, [])
        form = RubricCreate(
            question_type=kind,
            title="Pilot · " + title,
            subject_id=str(subject),
            source_refs=[str(sample)],
            model_answer=model,
            concepts=concepts,
            human_criteria=[
                dict(
                    id=f"h{i}",
                    name=name,
                    max=2,
                    anchors={
                        "0": "Missing",
                        "1": "Partly demonstrated",
                        "2": "Clearly demonstrated",
                    },
                )
                for i, name in enumerate(criteria)
            ],
        )
        rubric = rubric_admin_service.new_document(form, ObjectId(), 1, now)
        rubric.update(
            _id=ObjectId(),
            status="PUBLISHED",
            seed_set="pilot",
            expert_checked=False,
            author_note="AI-generated draft for local rehearsal. No expert approval.",
        )
        rubrics.append(rubric)
        questions.append(
            dict(
                **base,
                question_id=ObjectId(),
                version=1,
                type=kind,
                subject_id=subject,
                topic_ids=topic_ids,
                options=None,
                key={},
                prompt="[Pilot · unverified] " + prompt,
                assessment_mode="SEMANTIC" if points else "REVIEWER",
                rubric_version_id=rubric["_id"],
                max_mark=100 if kind == "ESSAY" else 20,
                generated=True,
                created_at=now,
                word_limit=None,
                pilot_title=title,
                journal_version_id=parent,
            )
        )

    for s, y, n, title, points in COACHING:
        original = journals[s, y, n]
        add(
            original["subject_id"],
            original["topic_ids"],
            "DESCRIPTIVE",
            original["prompt"],
            title,
            " ".join(point[1] for point in points),
            points,
            original["_id"],
        )
    for code, kind, prompt, example in WRITING:
        topic = topics[code]
        add(topic["subject_id"], [topic["_id"]], kind, prompt, topic["name"], example, [])
    indexes.ensure_all(db)
    for name, rows in [
        ("subjects", subjects),
        ("topics", list(topics.values())),
        ("sources", sources),
        ("resources", materials),
        ("rubric_versions", rubrics),
        ("question_versions", questions),
    ]:
        db[name].insert_many(rows)
        print(name, len(rows))
    for sub in subjects:
        refresh(sub["_id"], [t["_id"] for t in topics.values() if t["subject_id"] == sub["_id"]])
    private = Path(__file__).resolve().parents[1] / "storage" / "pilot-accounts.txt"
    private.parent.mkdir(parents=True, exist_ok=True)
    with private.open("x", encoding="utf-8") as out:
        for role in ["student", "reviewer"]:
            email = role + "@example.test"
            password = secrets.token_urlsafe(16)
            db.users.insert_one(
                dict(
                    email_normalized=email,
                    password_hash=passwords.hash_password(password),
                    name="Demo " + role,
                    role="ADMIN" if role == "reviewer" else "STUDENT",
                    reviewer_capability=role == "reviewer",
                    status="ACTIVE",
                    preferences=None,
                    created_at=now,
                    updated_at=now,
                )
            )
            print(email, password, file=out)
    print("Local demo credentials are in backend/storage/pilot-accounts.txt")


if __name__ == "__main__":
    main()
