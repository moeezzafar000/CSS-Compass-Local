"""T4: the M09 worker runs M05 on written answers and API-18 returns the evidence.

The model is replaced by the scripted encoder from tests/m05_samples.py, so these run in CI
without MiniLM. tests/test_semantic_minilm.py covers the real model locally.
"""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from bson import ObjectId

from app.ai.encoder import concept_vectors
from app.ai.errors import ModelUnavailableError
from app.repositories import attempts as attempts_repo
from app.services import assessment_engine, assessment_semantic
from app.services import semantic_evaluation as m05
from app.services.clock import utc_now
from tests.factories.learning import SUBJECT, make_resource
from tests.factories.practice import make_question, make_rubric, rubric_version_id
from tests.m05_samples import ScriptedEncoder
from tests.test_assessment_worker import answer, start, stored, submit

PUBLISHED = "6a1b00000000000000000a01"
DRAFT = "6a1b00000000000000000a02"
T1 = "6a1b00000000000000000c01"

S_DETECTED_1 = "The assembly agreed that the new state would protect its citizens."
S_DETECTED_2 = "Leaders explained that the plan gave provinces real powers over their budgets."
S_UNCERTAIN = "Some writers later argued that it shaped how courts read the law."
S_OTHER = "Many students remember the long debates that followed in the press for years."
ANSWER = f"{S_DETECTED_1} {S_DETECTED_2}\n{S_UNCERTAIN} {S_OTHER}"
SCORES = {
    S_DETECTED_1: {"c1": 0.8},
    S_DETECTED_2: {"c2": 0.75},
    S_UNCERTAIN: {"c3": 0.5},
    S_OTHER: {"c4": 0.1},
}


@pytest.fixture(autouse=True)
def _catalogue(db) -> Iterator[None]:
    for name in ("subjects", "topics", "worker_state", "resources"):
        db.drop_collection(name)
    db.subjects.insert_one(
        {
            "_id": ObjectId(SUBJECT),
            "code": "PA",
            "name": "Pakistan Affairs",
            "group": "COMPULSORY",
            "syllabus_version": "2026",
            "display_order": 1,
        }
    )
    make_resource(db, PUBLISHED, "NOTE", [T1])
    make_resource(db, DRAFT, "NOTE", [T1], status="DRAFT")
    concept_vectors.clear()
    yield
    for name in ("worker_state", "resources"):
        db.drop_collection(name)
    concept_vectors.clear()


@pytest.fixture
def written_attempt(client, signed_in, db) -> str:
    rubric = make_rubric(db, 1)
    db.rubric_versions.update_one(
        {"_id": rubric["_id"]},
        {"$set": {"concepts.3.resource_ids": [ObjectId(PUBLISHED), ObjectId(DRAFT)]}},
    )
    qid = make_question(db, 1, "DESCRIPTIVE", rubric_version_id=ObjectId(rubric_version_id(1)))
    attempt_id = start(client, signed_in, [qid])
    answer(client, signed_in, attempt_id, qid, 0, answer_text=ANSWER)
    submit(client, signed_in, attempt_id)
    return attempt_id


def use_scripted_encoder(monkeypatch, db) -> None:
    body = db.rubric_versions.find_one({"_id": ObjectId(rubric_version_id(1))})
    encoder = ScriptedEncoder(body, SCORES)
    monkeypatch.setattr(m05, "get_encoder", lambda: encoder)


def test_written_answer_gets_concept_evidence_and_no_mark(
    client, db, written_attempt, monkeypatch
) -> None:
    use_scripted_encoder(monkeypatch, db)
    assert assessment_engine.run_cycle().marked == 1
    attempt = stored(db, written_attempt)
    assert attempt["status"] == "COMPLETED_PARTIAL" and attempt["overall_mark"] is None

    body = client.get(f"/api/v1/attempts/{written_attempt}/results").json()
    item = body["items"][0]
    assert item["mark"] is None and item["item_status"] == "FEEDBACK_READY"
    assert item["method"] == "WRITTEN" and item["next_step"]
    assert not {"concepts","gaps","assessment","coverage_index","index_status","rubric_version"} & item.keys()
    assert "method" not in item["writing_check"]
    assert item["resource_links"] == [{"id": PUBLISHED, "title": "Resource 01", "type": "NOTE"}]
    assert S_DETECTED_1 in [row["quote"] for row in item["passages"]]
    for row in item["passages"]:
        assert ANSWER[row["start"]:row["end"]] == row["quote"]
        assert not {"similarity","status","id","weight"} & row.keys()
    stored_item = db.evaluations.find_one({"attempt_id": attempt["_id"]})["result_items"][0]
    assert stored_item["coverage_index"] is None
    statuses = {c["id"]: c["status"] for c in stored_item["concepts"]}
    assert statuses == {"c1": "detected", "c2": "detected", "c3": "uncertain", "c4": "not_detected"}
    assert stored_item["concepts"][3]["start"] is None
    assert stored_item["assessment"]["versions"]["config_id"] == assessment_semantic.CONFIG_ID
    assert item["writing_check"]["word_count"] == len(ANSWER.split())


def test_keyword_list_gets_guidance_only(client, signed_in, db, monkeypatch) -> None:
    make_rubric(db, 1)
    qid = make_question(db, 1, "DESCRIPTIVE", rubric_version_id=ObjectId(rubric_version_id(1)))
    attempt_id = start(client, signed_in, [qid])
    stuffing = "\n".join(["point 1, point 2, point 3, point 4"] * 3)
    answer(client, signed_in, attempt_id, qid, 0, answer_text=stuffing)
    submit(client, signed_in, attempt_id)
    use_scripted_encoder(monkeypatch, db)
    assessment_engine.run_cycle()
    item = db.evaluations.find_one({"attempt_id": ObjectId(attempt_id)})["result_items"][0]
    assert item["item_status"] == "GUIDANCE_ONLY" and item["mark"] is None
    assert {c["status"] for c in item["concepts"]} == {"not_assessed"}


def test_model_switched_off_is_feedback_unavailable(db, written_attempt) -> None:
    # CI default: SEMANTIC_MODEL_ENABLED=false. The attempt is still marked.
    assessment_engine.run_cycle()
    attempt = stored(db, written_attempt)
    assert attempt["status"] == "COMPLETED_PARTIAL"
    item = db.evaluations.find_one({"attempt_id": attempt["_id"]})["result_items"][0]
    assert item["item_status"] == "FEEDBACK_UNAVAILABLE" and item["mark"] is None
    assert item["assessment"]["reasons"][0]["code"] == "model_disabled"


def test_model_failing_while_enabled_retries_never_zero(db, written_attempt, monkeypatch) -> None:
    def broken():
        raise ModelUnavailableError("download failed")

    monkeypatch.setattr(m05, "get_encoder", broken)
    monkeypatch.setattr(
        assessment_semantic,
        "get_settings",
        lambda: type("S", (), {"semantic_model_enabled": True})(),
    )
    assert assessment_engine.run_cycle().retried == 1
    attempt = stored(db, written_attempt)
    assert attempt["status"] == "SUBMITTED" and attempt["overall_mark"] is None
    assert attempt["evaluation_error"] == "TransientEvaluationError"
    assert db.evaluations.count_documents({"attempt_id": attempt["_id"]}) == 0


def test_slow_marking_renews_the_lease(db, written_attempt, monkeypatch) -> None:
    now, token = utc_now(), "t1"
    attempt = attempts_repo.claim_next(now, now + assessment_engine.LEASE, token)
    keeper = assessment_engine.LeaseKeeper(attempt["_id"], token)
    keeper.renewed = now - timedelta(seconds=31)
    keeper()
    renewed_until = stored(db, written_attempt)["lease_until"].replace(tzinfo=now.tzinfo)
    assert renewed_until > now + timedelta(seconds=100)
    keeper.renewed = now - timedelta(seconds=31)
    keeper.token = "someone-else"
    with pytest.raises(assessment_engine.LeaseLostError):
        keeper()
