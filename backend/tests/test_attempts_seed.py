"""M03 against the demo seed content (data/fixtures via scripts.seed_build)."""

from bson import ObjectId

from scripts.seed_build import build, stable_id


def test_seeded_pakistan_affairs_bank(client, signed_in, db) -> None:
    data = build(publish=True).documents
    for name in ("subjects", "topics", "question_versions", "rubric_versions"):
        db.drop_collection(name)
        db[name].insert_many(data[name])
    subject = str(stable_id("subject", "PA"))
    body = {"mode": "QUESTION_BANK", "subject_id": subject, "question_count": 100}
    response = client.post("/api/v1/attempts", json=body, headers=signed_in)
    assert response.status_code == 201
    questions = response.json()["questions"]
    expected = sum(q["subject_id"] == ObjectId(subject) for q in data["question_versions"])
    assert len(questions) == expected
    snapshots = db.attempts.find_one({"_id": ObjectId(response.json()["id"])})["snapshots"]
    by_type = {}
    for snapshot in snapshots:
        by_type.setdefault(snapshot["type"], set()).add(snapshot["rubric_state"])
    assert by_type["DESCRIPTIVE"] == {"OK"}
    assert by_type["MCQ"] == by_type["SHORT"] == {"NOT_APPLICABLE"}
