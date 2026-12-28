from bson import ObjectId


def test_counts_and_visibility(client, db, signed_in):
    sid = ObjectId()
    db.subjects.insert_one({"_id": sid, "code": "CA", "name": "Current Affairs"})
    for seed in ["real", "placeholder", "pilot"]:
        db.question_versions.insert_one(
            {
                "status": "PUBLISHED",
                "type": "MCQ",
                "subject_id": sid,
                "seed_set": seed,
                "question_id": ObjectId(),
                "version": 1,
                "key": {"secret": True},
            }
        )
    db.resources.insert_one(
        {"type": "PAPER", "year": 2023, "status": "PUBLISHED", "subject_id": sid}
    )
    result = client.get("/api/v1/practice/inventory")
    assert result.status_code == 200
    assert "secret" not in result.text
    row = result.json()["subjects"][0]
    assert (
        row["mcqs"] == 2
        and row["years"] == [2023]
        and len(row["missing"]) == 10
        and 2026 in row["missing"]
    )
