import pytest
from bson import ObjectId


@pytest.mark.parametrize("kind", ["ESSAY", "PRECIS", "SHORT", "DESCRIPTIVE"])
def test_private_review(client, db, signed_in, login, register, kind):
    user = db.users.find_one()["_id"]
    aid, qid = ObjectId(), ObjectId()
    db.attempts.insert_one(
        {
            "_id": aid,
            "user_id": user,
            "status": "COMPLETED_PARTIAL",
            "responses": [{"question_id": qid, "answer_text": "My private response."}],
            "snapshots": [{"question_id": qid, "prompt": "Discuss.", "type": kind, "max_mark": 20}],
            "mirror_pending": True,
            "pending_evaluation": {
                "revision": 1,
                "result_items": [
                    {
                        "question_id": qid,
                        "type": kind,
                        "method": "HUMAN_REVIEW",
                        "item_status": "NEEDS_REVIEW",
                        "mark": None,
                    }
                ],
            },
        }
    )
    path = f"/api/v1/attempts/{aid}/reviews"
    url = f"{path}/{qid}"
    queue = "/api/v1/answer-reviews"
    db.review_requests.create_index(
        [("attempt_id", 1), ("question_ids", 1)],
        unique=True,
        partialFilterExpression={"active": True},
    )
    res = client.post(url, headers=signed_in)
    assert res.status_code == 201, res.text
    assert client.post(url, headers=signed_in).status_code == 409
    rid = res.json()["id"]
    action = f"{queue}/{rid}/"
    assert client.get(queue).status_code == 403

    def signin(email):
        return {"X-CSRF-Token": login(email=email).json()["csrf_token"]}

    for name in ["first", "other", "admin", "peer"]:
        email = f"{name}@example.test"
        assert register(email=email).status_code == 201
        if name != "peer":
            db.users.update_one(
                {"email_normalized": email},
                {"$set": {"role": "ADMIN", "reviewer_capability": name != "admin"}},
            )
    signin("admin@example.test")
    assert client.get(queue).status_code == 403
    first = signin("first@example.test")
    assert "private" not in client.get(queue).text
    assert client.post(action + "claim", json={"revision": 1}, headers=first).status_code == 200
    assigned = next(r for r in client.get(queue).json() if r["id"] == rid)
    assert assigned["answer"] == "My private response."
    payload = {
        "revision": 2,
        "criterion": assigned["criteria"][0],
        "quote": "private",
        "feedback": "Explain",
        "next_step": "Use an example",
    }
    other = signin("other@example.test")
    assert rid not in client.get(queue).text
    assert client.post(action + "claim", json={"revision": 1}, headers=other).status_code == 409
    assert client.post(action + "release", json=payload, headers=other).status_code == 404
    first = signin("first@example.test")
    assert (
        client.post(
            action + "release", json={**payload, "quote": "fake"}, headers=first
        ).status_code
        == 422
    )
    assert client.post(action + "release", json=payload, headers=first).status_code == 200
    peer = signin("peer@example.test")
    assert client.get(path).json() == []
    assert client.post(url, headers=peer).status_code == 404
    appeal = {"revision": 3, "reason": "Added an example", "revision_text": "Edited answer"}
    assert client.post(action + "appeal", json=appeal, headers=peer).status_code == 409
    student = signin("student1@example.test")
    assert client.get(path).json()[0]["history"][-1]["feedback"] == "Explain"
    result = client.post(action + "appeal", json=appeal, headers=student)
    assert result.status_code == 200
    assert len(result.json()["history"]) == 4
    assert (
        db.attempts.find_one({"_id": aid})["responses"][0]["answer_text"] == "My private response."
    )
    assert db.review_requests.find_one({"_id": ObjectId(rid)})["answer"] == "Edited answer"
