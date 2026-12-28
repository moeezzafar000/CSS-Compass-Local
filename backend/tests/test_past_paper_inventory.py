"""A1.5 / M06 FR-031: the trends read shows which papers and questions it counted, and what is
missing. Synthetic records only; nothing here imports or stands in for real FPSC papers."""

import time

import pytest
from bson import ObjectId

from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, T3, make_subject, make_topic

URL = "/api/v1/topics/trends"
_counter = iter(range(1, 100_000))


def add(db, year, number, topic=T1, subject=SUBJECT, version=1, question=None, **fields) -> None:
    n = next(_counter)
    db.question_versions.insert_one(
        {
            "_id": ObjectId(f"f{n:023x}"),
            "question_id": question or ObjectId(f"e{n:023x}"),
            "version": version,
            "status": "PUBLISHED",
            "subject_id": ObjectId(subject),
            "topic_ids": [ObjectId(topic)]
            if isinstance(topic, str)
            else [ObjectId(t) for t in topic],
            "past_paper": {"year": year, "question_no": number},
            **fields,
        }
    )


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "paper_inventory"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    for order, topic in enumerate((T1, T2, T3), start=1):
        make_topic(db, topic, order=order)


def get(client, subject=SUBJECT, **params) -> dict:
    response = client.get(URL, params={"subject_id": subject, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_each_topic_lists_the_year_and_number_of_its_questions(client, signed_in, db) -> None:
    add(db, 2022, 4, T1)
    add(db, 2021, 2, T1)
    add(db, 2021, 5, T2)
    items = {i["name"]: i for i in get(client)["items"]}
    assert items["Topic 1"]["questions"] == [
        {"year": 2021, "question_no": 2, "topic_count": 1},
        {"year": 2022, "question_no": 4, "topic_count": 1},
    ]
    assert items["Topic 2"]["questions"] == [{"year": 2021, "question_no": 5, "topic_count": 1}]


def test_a_multi_tagged_question_appears_under_each_of_its_topics(client, signed_in, db) -> None:
    add(db, 2021, 3, [T1, T2])
    items = {i["name"]: i for i in get(client)["items"]}
    for name in ("Topic 1", "Topic 2"):
        assert items[name]["questions"] == [{"year": 2021, "question_no": 3, "topic_count": 2}]
    assert get(client)["questions_counted"] == 1


def test_the_inventory_lists_every_paper_with_its_question_count(client, signed_in, db) -> None:
    for number in (1, 2, 3):
        add(db, 2021, number)
    add(db, 2023, 1)
    body = get(client)
    assert body["papers"] == [
        {"year": 2021, "questions": 3, "weight": 0.3333, "expected_questions": None},
        {"year": 2023, "questions": 1, "weight": 1.0, "expected_questions": None},
    ]
    assert body["paper_years"] == [2021, 2023]


def test_years_missing_between_recorded_papers_are_named(client, signed_in, db) -> None:
    for year in (2019, 2020, 2023):
        add(db, year, 1)
    body = get(client)
    assert body["missing_years"] == [2021, 2022]
    assert any("2021" in line and "2022" in line for line in body["limitations"])


def test_a_complete_run_of_years_has_no_gap_notice(client, signed_in, db) -> None:
    for year in range(2019, 2024):
        add(db, year, 1)
    body = get(client)
    assert body["missing_years"] == []
    assert not any("no paper recorded" in line.lower() for line in body["limitations"])


def test_the_year_window_limits_what_counts_as_missing(client, signed_in, db) -> None:
    for year in (2018, 2022, 2023):
        add(db, year, 1)
    assert get(client, from_year=2022, to_year=2023)["missing_years"] == []
    assert get(client)["missing_years"] == [2019, 2020, 2021]


def test_limitations_always_say_what_the_counts_cover(client, signed_in, db) -> None:
    empty = get(client)
    assert empty["papers"] == [] and empty["missing_years"] == []
    assert any("transcribed" in line.lower() for line in empty["limitations"])
    add(db, 2021, 1)
    thin = get(client)
    assert any("fewer than 5" in line or "5 papers" in line for line in thin["limitations"])
    for year in range(2019, 2024):
        add(db, year, 2)
    full = get(client)
    assert full["enough_data"] is True
    assert any("transcribed" in line.lower() for line in full["limitations"])


def test_the_question_count_does_not_know_the_real_paper_size(client, signed_in, db) -> None:
    add(db, 2021, 1)
    note = " ".join(get(client)["limitations"]).lower()
    assert "how many questions" in note


def test_two_published_versions_of_one_question_count_once(client, signed_in, db) -> None:
    """A crash while approving can leave version 1 and 2 both published (content_workflow)."""
    family = ObjectId()
    add(db, 2021, 1, T1, version=1, question=family)
    add(db, 2022, 1, T1, version=2, question=family)  # the newer version carries the corrected year
    body = get(client)
    assert body["questions_counted"] == 1
    assert body["paper_years"] == [2022]
    assert body["items"][0]["questions"] == [{"year": 2022, "question_no": 1, "topic_count": 1}]


def test_a_record_with_an_unusable_year_is_left_out(client, signed_in, db) -> None:
    add(db, 2021, 1)
    for broken in (None, {"year": "2021"}, {"question_no": 4}):
        n = next(_counter)
        db.question_versions.insert_one(
            {
                "question_id": ObjectId(f"e{n:023x}"),
                "version": 1,
                "status": "PUBLISHED",
                "subject_id": ObjectId(SUBJECT),
                "topic_ids": [ObjectId(T1)],
                "past_paper": broken,
            }
        )
    assert get(client)["questions_counted"] == 1


def test_a_legacy_record_without_a_number_still_counts(client, signed_in, db) -> None:
    n = next(_counter)
    db.question_versions.insert_one(
        {
            "_id": ObjectId(f"f{n:023x}"),
            "question_id": ObjectId(f"e{n:023x}"),
            "version": 1,
            "status": "PUBLISHED",
            "subject_id": ObjectId(SUBJECT),
            "topic_ids": [ObjectId(T1)],
            "past_paper": {"year": 2021},
        }
    )
    [item] = get(client)["items"]
    assert item["questions"] == [{"year": 2021, "question_no": None, "topic_count": 1}]


# ---- the planned dataset ------------------------------------------------------------------


def test_a_dataset_of_the_planned_size_reads_correctly(client, signed_in, db) -> None:
    """Synthetic stand-in for the future inventory: 2 subjects x 10 papers (2016 to 2025) x 7
    written questions = 140 records. Proves the read handles the size; it is not real data."""
    for subject, topics in ((SUBJECT, (T1, T2)), (OTHER_SUBJECT, (T3,))):
        for year in range(2016, 2026):
            for number in range(1, 8):
                add(db, year, number, topics[number % len(topics)], subject)
    assert db.question_versions.count_documents({}) == 140
    started = time.perf_counter()
    first = get(client)
    second = get(client, subject=OTHER_SUBJECT)
    elapsed = time.perf_counter() - started
    for body in (first, second):
        assert body["papers_counted"] == 10
        assert body["questions_counted"] == 70
        assert body["enough_data"] is True
        assert body["missing_years"] == []
        assert [p["questions"] for p in body["papers"]] == [7] * 10
    assert elapsed < 2


def test_one_missing_paper_in_the_planned_range_is_reported(client, signed_in, db) -> None:
    for year in range(2016, 2026):
        if year != 2019:
            add(db, year, 1)
    body = get(client)
    assert body["papers_counted"] == 9
    assert body["missing_years"] == [2019]
