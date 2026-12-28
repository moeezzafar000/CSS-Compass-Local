"""Synthetic request bodies for M10 tests."""

from bson import ObjectId

SUBJECT = "a" * 24
TOPIC = "b" * 24
SOURCE = "c" * 24
RUBRIC = "d" * 24
MATERIALS = "/api/v1/admin/materials"
QUESTIONS = "/api/v1/admin/questions"
RUBRICS = "/api/v1/admin/rubrics"
PA_SUBJECT = "e" * 24  # tests insert it with code PA
ESSAY_SUBJECT = "f" * 24  # code ENG-ESSAY


def material(**overrides) -> dict:
    return {
        "type": "NOTE",
        "title": "Synthetic note",
        "subject_id": SUBJECT,
        "topic_ids": [TOPIC],
        "source_id": SOURCE,
        "body_markdown": "# Heading\n\nTeam-written test text.",
        **overrides,
    }


def mcq(**overrides) -> dict:
    return {
        "type": "MCQ",
        "prompt": "Synthetic question?",
        "subject_id": SUBJECT,
        "topic_ids": [TOPIC],
        "source_id": SOURCE,
        "options": [{"id": "a", "text": "First"}, {"id": "b", "text": "Second"}],
        "key": {"option_id": "b"},
        "max_mark": 1,
        **overrides,
    }


def written(question_type: str, **overrides) -> dict:
    body = mcq(type=question_type, key={}, rubric_version_id=RUBRIC, max_mark=20)
    del body["options"]
    return {**body, **overrides}


def concept(concept_id: str, **overrides) -> dict:
    return {
        "id": concept_id,
        "description": f"Synthetic expected point {concept_id}",
        "aliases": [f"phrase {concept_id}", f"other phrase {concept_id}"],
        "weight": 1,
        **overrides,
    }


def criterion(criterion_id: str = "h1", **overrides) -> dict:
    return {
        "id": criterion_id,
        "name": "Synthetic criterion",
        "max": 2,
        "anchors": {"0": "Absent", "1": "Partial", "2": "Clear"},
        **overrides,
    }


def concept_rubric(**overrides) -> dict:
    return {
        "question_type": "DESCRIPTIVE",
        "title": "Synthetic rubric",
        "subject_id": PA_SUBJECT,
        "model_answer": "A synthetic model answer.",
        "concepts": [concept(f"c{n}") for n in range(1, 5)],
        "human_criteria": [criterion()],
        "source_refs": [SOURCE],
        **overrides,
    }


def essay_rubric(**overrides) -> dict:
    return {
        "question_type": "ESSAY",
        "title": "Synthetic essay rubric",
        "subject_id": ESSAY_SUBJECT,
        # The pilot essay rubric: five criteria scored 0 to 2 (SRS 4.9.2, D55).
        "human_criteria": [
            criterion(name)
            for name in ("thesis", "argument", "evidence", "organization", "language")
        ],
        "source_refs": [SOURCE],
        **overrides,
    }


def seed_catalogue(db, question_type: str | None = None) -> None:
    """FR-055 (D55): the subject, topic, source and (for a written type) rubric that the sample
    bodies name, so a sample question can be submitted and approved."""
    db.subjects.replace_one(
        {"_id": ObjectId(SUBJECT)},
        {
            "code": "SAMPLE",
            "name": "Sample subject",
            "group": "COMPULSORY",
            "syllabus_version": "2026",
            "display_order": 99,
            "available_content_count": 0,
        },
        upsert=True,
    )
    db.topics.replace_one(
        {"_id": ObjectId(TOPIC)},
        {
            "subject_id": ObjectId(SUBJECT),
            "parent_id": None,
            "code": "SAMPLE-1",
            "name": "Sample topic",
            "syllabus_version": "2026",
            "display_order": 1,
            "available_content_count": 0,
        },
        upsert=True,
    )
    db.sources.update_one(
        {"_id": ObjectId(SOURCE)},
        {"$setOnInsert": {"publisher": "Test", "title": "Test"}},
        upsert=True,
    )
    if question_type is not None:
        rubric_record(db, question_type, SUBJECT)


def rubric_record(db, question_type: str, subject_id: str, rubric_id: str = RUBRIC) -> None:
    """A stored rubric version that a sample written question can point at (D55)."""
    db.rubric_versions.replace_one(
        {"_id": ObjectId(rubric_id)},
        {
            "rubric_id": ObjectId(),
            "version": 1,
            "question_type": question_type,
            "subject_id": ObjectId(subject_id),
            "status": "PUBLISHED",
            "concepts": [],
            "human_criteria": [],
        },
        upsert=True,
    )
