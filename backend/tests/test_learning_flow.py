"""A1.9: FR-004 subject progress, FR-070 next action, FR-075 related notes and practice.

Synthetic data inserted straight into the `_test` database (same approach as the M04 tests).
"""

import pytest
from bson import ObjectId

from tests.conftest import EMAIL
from tests.factories.learning import (
    BASE_TIME,
    OTHER_SUBJECT,
    SUBJECT,
    T1,
    T2,
    T3,
    A,
    make_marked_attempt,
    make_resource,
    make_subject,
    make_topic,
    oid,
    open_resource,
    question,
    seed_catalogue,
)
from tests.factories.practice import make_question
from tests.test_lectures import make_lecture

PROGRESS = "/api/v1/me/subject-progress"
NEXT = "/api/v1/me/next-action"
COLLECTIONS = (
    "attempts",
    "evaluations",
    "subjects",
    "topics",
    "activity_events",
    "question_versions",
)


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in COLLECTIONS:
        db.drop_collection(name)


@pytest.fixture
def user_id(db, signed_in) -> ObjectId:
    return db.users.find_one({"email_normalized": EMAIL})["_id"]


def attempt(db, user_id, answers: dict[int, bool], status: str = "SUBMITTED", subject=SUBJECT):
    """A handed-in attempt; `answers` maps question number -> answered (False = left blank)."""
    numbers = list(answers)
    db.attempts.insert_one(
        {
            "user_id": user_id,
            "subject_id": ObjectId(subject),
            "mode": "TOPIC",
            "status": status,
            "active": status == "IN_PROGRESS",
            "snapshots": [{"question_id": ObjectId(question(n)), "type": "MCQ"} for n in numbers],
            "responses": [
                {
                    "question_id": ObjectId(question(n)),
                    "answer_text": None,
                    "selected_option_id": "A" if answers[n] else None,
                    "saved_at": BASE_TIME if answers[n] else None,
                }
                for n in numbers
            ],
            "started_at": BASE_TIME,
            "submitted_at": BASE_TIME,
            "revision": 1,
        }
    )


def row(client, subject: str = SUBJECT) -> dict:
    items = client.get(PROGRESS).json()["items"]
    return next(item for item in items if item["subject_id"] == subject)


# ---- FR-004: GET /me/subject-progress ------------------------------------------------


def test_progress_needs_a_student_session(client, admin) -> None:
    assert client.get(PROGRESS).status_code == 403  # an admin has no study progress


def test_progress_needs_a_session(client) -> None:
    assert client.get(PROGRESS).status_code == 401


def test_a_subject_with_nothing_published_shows_zero_available(client, db, user_id) -> None:
    make_subject(db)
    assert row(client) == {
        "subject_id": SUBJECT,
        "subject_name": "Subject 1",
        "questions_attempted": 0,
        "questions_available": 0,
        "resources_opened": 0,
        "resources_available": 0,
    }


def test_no_subjects_gives_an_empty_list(client, db, user_id) -> None:
    assert client.get(PROGRESS).json() == {"items": []}


def test_counts_are_distinct_and_only_for_published_items(client, db, user_id) -> None:
    seed_catalogue(db)
    for n in (1, 2, 3):
        make_question(db, n, topic_ids=[T1])
    make_question(db, 4, status="DRAFT")
    make_question(db, 5, status="WITHDRAWN")
    attempt(db, user_id, {1: True, 2: True, 4: True, 5: True})
    attempt(db, user_id, {1: True, 3: False})  # question 1 again; 3 left blank
    open_resource(db, user_id, A[1])
    open_resource(db, user_id, A[1])  # repeat opens count once
    open_resource(db, user_id, A[3], "DOWNLOADED")
    open_resource(db, user_id, A[2])  # A2 is published but not opened by the others
    published = db.resources.count_documents(
        {"subject_id": ObjectId(SUBJECT), "status": "PUBLISHED"}
    )
    result = row(client)
    assert result["questions_available"] == 3  # the draft and the withdrawn one are left out
    assert result["questions_attempted"] == 2  # 1 and 2; 4 and 5 are not published, 3 was blank
    assert result["resources_available"] == published
    assert result["resources_opened"] == 3
    assert result["resources_opened"] <= result["resources_available"]


def test_an_unsubmitted_attempt_is_not_counted(client, db, user_id) -> None:
    make_subject(db)
    make_question(db, 1)
    attempt(db, user_id, {1: True}, status="IN_PROGRESS")
    assert row(client)["questions_attempted"] == 0


def test_withdrawn_resources_leave_both_numbers(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_resource(db, A[1], "NOTE", [T1])
    make_resource(db, A[2], "NOTE", [T1])
    open_resource(db, user_id, A[1])
    open_resource(db, user_id, A[2])
    db.resources.update_one({"_id": ObjectId(A[2])}, {"$set": {"status": "WITHDRAWN"}})
    result = row(client)
    assert (result["resources_opened"], result["resources_available"]) == (1, 1)


def test_only_compulsory_subjects_are_listed(client, db, user_id) -> None:
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, group="OPTIONAL", order=2)
    assert [item["subject_id"] for item in client.get(PROGRESS).json()["items"]] == [SUBJECT]


def test_another_students_history_is_never_counted(client, db, user_id, register, login) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_question(db, 1)
    make_resource(db, A[1], "NOTE", [T1])
    attempt(db, user_id, {1: True})
    open_resource(db, user_id, A[1])
    client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": client.cookies.get("csrf_token", "")}
    )
    assert register(email="second@example.test").status_code == 201
    assert login(email="second@example.test").status_code == 200
    result = row(client)
    assert (result["questions_attempted"], result["resources_opened"]) == (0, 0)
    assert (result["questions_available"], result["resources_available"]) == (1, 1)


# ---- FR-070: GET /me/next-action ------------------------------------------------------


def test_next_action_needs_a_student(client, admin) -> None:
    assert client.get(NEXT).status_code == 403


def test_a_new_student_gets_a_starting_suggestion_with_resource_and_practice(
    client, db, user_id
) -> None:
    seed_catalogue(db)
    make_question(db, 1, topic_ids=[T1])
    body = client.get(NEXT).json()
    assert (body["state"], body["cold_start"]) == ("RESOURCE", True)
    assert body["message"].startswith("Starting suggestion")
    item = body["item"]
    assert item["topic_id"] == T1
    assert (item["topic_name"], item["subject_name"]) == ("Topic 1", "Subject 1")
    assert item["resources"][0]["id"] in (A[4], A[5])
    assert item["practice"] == {"subject_id": SUBJECT, "topic_ids": [T1]}
    assert body["practice_questions"] == 1


def test_a_weak_topic_with_no_published_resource_is_an_explicit_state(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_resource(db, A[1], "NOTE", [T1], status="DRAFT")  # not published: not offered
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T2], "max_mark": 1, "mark": 0}
        for n in (1, 2, 3)
    ]
    make_marked_attempt(db, user_id, items)
    body = client.get(NEXT).json()
    assert body["state"] == "NO_RESOURCE"
    assert body["item"]["topic_id"] == T2  # the weak topic, not the first syllabus topic
    assert body["item"]["resources"] == []
    assert body["item"]["label"] == "NEEDS_PRACTICE"
    assert body["item"]["evidence_count"] == 3
    assert body["alternative"] is None  # nothing else to offer either
    assert body["practice_questions"] == 0  # and it says so: nothing to practise yet either


def test_the_neediest_topic_is_not_skipped_when_it_has_no_resource(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_resource(db, A[1], "NOTE", [T1])  # a resource for a topic the student has not tried
    make_question(db, 1, topic_ids=[T2])
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T2], "max_mark": 1, "mark": 0}
        for n in (1, 2, 3)
    ]
    make_marked_attempt(db, user_id, items)
    recommended = client.get("/api/v1/me/recommendations").json()["items"]
    assert [item["topic_id"] for item in recommended] == [T1]  # API-20 skips the weak T2
    body = client.get(NEXT).json()
    assert body["state"] == "NO_RESOURCE"
    assert body["item"]["topic_id"] == T2
    assert body["item"]["topic_name"] == "Topic 2"
    assert body["alternative"]["topic_id"] == T1
    assert body["alternative"]["resources"][0]["id"] == A[1]
    assert body["practice_questions"] == 1


def test_a_weak_topic_that_has_a_resource_is_the_next_action(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_resource(db, A[1], "NOTE", [T1])
    make_resource(db, A[2], "NOTE", [T2])
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T2], "max_mark": 1, "mark": 0}
        for n in (1, 2, 3)
    ]
    make_marked_attempt(db, user_id, items)
    body = client.get(NEXT).json()
    assert body["state"] == "RESOURCE"
    assert body["item"]["topic_id"] == T2
    assert body["alternative"] is None


def test_a_cold_start_with_nothing_published_still_names_the_first_topic(
    client, db, user_id
) -> None:
    make_subject(db)
    make_topic(db, T1)
    body = client.get(NEXT).json()
    assert body["state"] == "NO_RESOURCE"
    assert body["cold_start"] is True
    assert body["item"]["topic_id"] == T1
    assert "smoothed_score" not in body["item"]  # never a made-up 0


def test_nothing_to_suggest_without_a_syllabus(client, db, user_id) -> None:
    body = client.get(NEXT).json()
    assert body["state"] == "NONE"
    assert body["item"] is None


def test_strong_everywhere_is_none_not_an_invented_task(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T1], "max_mark": 1, "mark": 1}
        for n in (1, 2, 3, 4)
    ]
    make_marked_attempt(db, user_id, items)
    body = client.get(NEXT).json()
    assert body["state"] == "NONE"
    assert body["message"].startswith("You are strong")


def test_next_action_ignores_other_students_marks(client, db, user_id) -> None:
    make_subject(db)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_resource(db, A[1], "NOTE", [T1])
    make_resource(db, A[2], "NOTE", [T2])
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T2], "max_mark": 1, "mark": 0}
        for n in (1, 2, 3)
    ]
    make_marked_attempt(db, ObjectId(oid("1", 5)), items)  # someone else's weak topic
    body = client.get(NEXT).json()
    assert body["cold_start"] is True
    assert body["item"]["topic_id"] == T1


def test_recommendation_items_now_carry_names(client, db, user_id) -> None:
    seed_catalogue(db)
    item = client.get("/api/v1/me/recommendations").json()["items"][0]
    assert (item["topic_name"], item["subject_name"]) == ("Topic 1", "Subject 1")


# ---- FR-075: GET /lectures/{id}/related -------------------------------------------------


def related(client, lecture_id: str):
    return client.get(f"/api/v1/lectures/{lecture_id}/related")


def test_related_needs_a_session(client) -> None:
    assert related(client, "e" * 24).status_code == 401


def test_related_lists_published_notes_that_share_a_topic(client, db, signed_in) -> None:
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    lecture = make_lecture(db, 1, topic_ids=[ObjectId(T1), ObjectId(T2)])
    make_resource(db, A[1], "NOTE", [T1])
    make_resource(db, A[2], "NOTE", [T1, T2])  # shares two topics: first
    make_resource(db, A[3], "NOTE", [T3])  # no shared topic
    make_resource(db, A[4], "NOTE", [T1], status="DRAFT")
    make_resource(db, A[5], "NOTE", [T1], status="WITHDRAWN")
    make_resource(db, A[6], "MODEL_ANSWER", [T1])  # not a note
    make_resource(db, A[7], "NOTE", [T1], subject_id=OTHER_SUBJECT)  # another subject
    make_question(db, 1, topic_ids=[T1])
    make_question(db, 2, topic_ids=[T2])
    make_question(db, 3, topic_ids=[T3])
    make_question(db, 4, topic_ids=[T1], status="DRAFT")
    body = related(client, lecture).json()
    assert [note["id"] for note in body["notes"]] == [A[2], A[1]]
    assert body["practice"] == {"subject_id": SUBJECT, "topic_ids": [T1, T2]}
    assert body["practice_questions"] == 2


def test_related_with_nothing_shared_is_empty_not_an_error(client, db, signed_in) -> None:
    make_subject(db)
    make_topic(db, T1)
    lecture = make_lecture(db, 1)
    body = related(client, lecture).json()
    assert body["notes"] == []
    assert body["practice_questions"] == 0
    assert body["practice"] == {"subject_id": SUBJECT, "topic_ids": [T1]}


def test_related_keeps_at_most_five_notes(client, db, signed_in) -> None:
    make_subject(db)
    make_topic(db, T1)
    lecture = make_lecture(db, 1)
    for n in range(1, 8):
        make_resource(db, oid("a", n), "NOTE", [T1])
    assert len(related(client, lecture).json()["notes"]) == 5


@pytest.mark.parametrize("status", ["DRAFT", "WITHDRAWN", "REJECTED"])
def test_related_for_a_lecture_that_is_not_published_is_404(client, db, signed_in, status) -> None:
    make_subject(db)
    make_topic(db, T1)
    lecture = make_lecture(db, 1, status=status)
    assert related(client, lecture).status_code == 404


def test_related_for_a_malformed_id_is_404(client, signed_in) -> None:
    assert related(client, "nope").status_code == 404


def test_related_never_leaks_bodies_or_file_keys(client, db, signed_in) -> None:
    make_subject(db)
    make_topic(db, T1)
    lecture = make_lecture(db, 1)
    make_resource(db, A[1], "NOTE", [T1])
    note = related(client, lecture).json()["notes"][0]
    assert "body_markdown" not in note and "file_key" not in note
