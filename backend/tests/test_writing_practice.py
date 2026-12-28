"""M03 writing practice from past papers (D60): unmarked, labelled, kept out of other pools.

All questions here are made up.
"""

import pytest
from bson import ObjectId
from pydantic import TypeAdapter, ValidationError

from app.errors import AppError
from app.repositories import question_versions
from app.schemas.questions import PracticeQuestion, QuestionUpdate
from app.services import assessment_engine, question_admin_service
from tests.factories.learning import SUBJECT, T1, make_subject, make_topic, oid
from tests.factories.practice import make_question
from tests.test_load_content import SOURCES, _write, demo  # noqa: F401

LIST = "/api/v1/practice/writing"
ATTEMPTS = "/api/v1/attempts"
BASED = {
    "subject_code": "PA",
    "year": 2016,
    "question_no": 2,
    "paper_kind": "FPSC",
    "paper_url": "https://example.test/paper.pdf",
    "wording_by": "CLAUDE",
    "expert_checked": False,
}


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)


def practice(db, n: int, **fields) -> str:
    fields.setdefault("based_on", {**BASED, "question_no": n})
    return make_question(
        db,
        n,
        "DESCRIPTIVE",
        practice_only=True,
        assessment_mode="UNMARKED",
        key={},
        **fields,
    )


def test_students_see_labelled_published_questions_only(client, signed_in, db) -> None:
    practice(db, 1)
    practice(db, 2, status="DRAFT")
    practice(db, 3, based_on={**BASED, "question_no": 3, "paper_kind": "THIRD_PARTY"})
    make_question(db, 4)  # an ordinary MCQ is not listed
    items = client.get(LIST).json()["items"]
    assert [i["question_no"] for i in items] == [1, 3]
    first, third = items
    assert first["label"].startswith("Based on ") and first["label"].endswith("2016, Q1")
    assert "external archive" in third["label"]
    assert "not the exact FPSC wording" in first["notice"]
    assert "AI practice marks" in first["notice"]
    assert set(first) >= {"paper_url", "paper_kind", "prompt", "question_id"}
    assert "key" not in first and "rubric" not in first


def test_the_list_filters_by_subject_and_needs_a_student(client, signed_in, db) -> None:
    practice(db, 1)
    assert client.get(LIST, params={"subject_id": "9" * 24}).json()["total"] == 0
    assert client.get(LIST, params={"subject_id": SUBJECT}).json()["total"] == 1
    client.cookies.clear()
    assert client.get(LIST).status_code == 401


def test_practice_questions_stay_out_of_the_other_pools(db) -> None:
    ids = {practice(db, 1), make_question(db, 2)}
    pool = question_versions.find_published_ids(ObjectId(SUBJECT), None)
    assert len(pool) == 1 and len(ids) == 2
    counts = question_versions.published_question_ids_by_subject([ObjectId(SUBJECT)])
    assert len(counts[ObjectId(SUBJECT)]) == 1
    assert len(question_versions.find_published_outline(ObjectId(SUBJECT))) == 1
    assert question_versions.find_past_paper_questions(ObjectId(SUBJECT), None, None) == []


def test_a_practice_question_needs_no_rubric_to_be_reviewed(db) -> None:
    practice(db, 1)
    document = db.question_versions.find_one({"practice_only": True})
    question_admin_service.require_complete(document)  # does not raise


def test_a_practice_question_is_checked_as_practice_before_approval(db) -> None:
    make_topic(db, T1)
    qid = practice(db, 1)
    document = db.question_versions.find_one({"question_id": ObjectId(qid)})
    with pytest.raises(AppError) as unknown:  # the source must exist, as for any question
        question_admin_service.require_publishable(document)
    assert unknown.value.fields[0].path == "source_id"
    db.sources.insert_one({"_id": ObjectId(oid("e", 1))})
    question_admin_service.require_publishable(document)  # no rubric, key or type rule applies
    broken = {**document, "based_on": {**BASED, "expert_checked": True}}
    with pytest.raises(AppError):
        question_admin_service.require_publishable(broken)


def test_a_practice_question_cannot_be_revised_into_an_ordinary_one(db) -> None:
    qid = practice(db, 1)
    version = db.question_versions.find_one({"question_id": ObjectId(qid)})["_id"]
    with pytest.raises(AppError) as refused:
        question_admin_service.revise(str(version), QuestionUpdate(expected_revision=1, prompt="x"))
    assert refused.value.status == 422


def test_the_schema_refuses_a_rubric_a_past_paper_block_or_a_different_label() -> None:
    base = {
        "type": "DESCRIPTIVE",
        "practice_only": True,
        "prompt": "Explain something.",
        "subject_id": SUBJECT,
        "topic_ids": [SUBJECT],
        "source_id": SUBJECT,
        "max_mark": 20,
        "based_on": BASED,
    }
    adapter = TypeAdapter(PracticeQuestion)
    assert adapter.validate_python(base).based_on.expert_checked is False
    for bad in (
        {"past_paper": {"year": 2016, "question_no": 2}},
        {"rubric_version_id": SUBJECT},
        {"based_on": {**BASED, "expert_checked": True}},
        {"based_on": {**BASED, "wording_by": "A subject expert"}},
        {"based_on": {**BASED, "paper_url": "http://insecure.test/x"}},
    ):
        with pytest.raises(ValidationError):
            adapter.validate_python({**base, **bad})


def test_disabled_model_preserves_answer_without_a_fabricated_mark(client, signed_in, db) -> None:
    qid = practice(db, 1)
    body = {"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_ids": [qid]}
    started = client.post(ATTEMPTS, json=body, headers=signed_in)
    assert started.status_code == 201, started.text
    attempt_id = started.json()["id"]
    assert started.json()["questions"][0]["marking_mode"] == "AI_ESTIMATE"
    saved = client.put(
        f"{ATTEMPTS}/{attempt_id}/responses/{qid}",
        json={"answer_text": "My own answer in a few words.", "expected_revision": 0},
        headers=signed_in,
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"{ATTEMPTS}/{attempt_id}/submit", headers=signed_in).status_code == 202
    assessment_engine.run_cycle()
    results = client.get(f"{ATTEMPTS}/{attempt_id}/results").json()
    [item] = results["items"]
    assert item["item_status"] == "FEEDBACK_UNAVAILABLE" and item["mark"] is None
    assert item["method"] == "WRITTEN"
    assert item["feedback"] == [] and item["passages"] == []
    assert "concepts" not in item and "coverage_index" not in item
    assert item["answer_text"] == "My own answer in a few words."
    assert results["overall_mark"] is None  # never a made-up 0
    assert results["status"] == "COMPLETED_PARTIAL"


def test_a_batch_loads_practice_questions_as_drafts_until_approved(demo, tmp_path) -> None:  # noqa: F811
    from scripts import load_content

    folder = tmp_path / "b1"
    _write(
        folder,
        "questions_descriptive.json",
        "questions",
        [
            {
                "key": "WP-PA-2016-Q2",
                "subject": "PA",
                "topics": ["PA-02"],
                "source": "SRC-BATCH",
                "prompt": "Explain something in our own words.",
                "max_mark": 20,
                "practice_only": True,
                "based_on": BASED,
            }
        ],
    )
    (folder / "sources.csv").write_text(SOURCES, encoding="utf-8")
    assert load_content.main(["--batches", str(tmp_path)]) == 0
    from scripts.seed_build import stable_id

    row = demo.question_versions.find_one({"_id": stable_id("question_version", "WP-PA-2016-Q2")})
    assert row["status"] == "DRAFT"  # no approval.json: a reviewer decides
    assert row["practice_only"] is True and row["rubric_version_id"] is None
    assert "past_paper" not in row and row["assessment_mode"] == "UNMARKED"
    assert row["based_on"]["wording_by"] == "CLAUDE"
