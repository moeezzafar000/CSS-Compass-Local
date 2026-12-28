"""M06 API-22 GET /topics/trends on synthetic past-paper questions."""

from fractions import Fraction

import pytest
from bson import ObjectId

from app.schemas.trends import TrendQuery
from app.services import trends
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, T3, make_subject, make_topic

URL = "/api/v1/topics/trends"
_counter = iter(range(1, 10_000))


def add_question(db, year: int, topic: str, subject: str = SUBJECT, status: str = "PUBLISHED"):
    n = next(_counter)
    db.question_versions.insert_one(
        {
            "_id": ObjectId(f"f{n:023x}"),
            "question_id": ObjectId(f"e{n:023x}"),
            "version": 1,
            "status": status,
            "subject_id": ObjectId(subject),
            "topic_ids": [ObjectId(topic)],
            "past_paper": {"year": year, "question_no": n},
        }
    )


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    for order, topic in enumerate((T1, T2, T3), start=1):
        make_topic(db, topic, order=order)


def get(client, **params):
    return client.get(URL, params={"subject_id": SUBJECT, **params})


def test_requires_a_session(client) -> None:
    assert client.get(URL, params={"subject_id": SUBJECT}).status_code == 401


def test_subject_is_required_and_checked(client, signed_in) -> None:
    assert client.get(URL).status_code == 422
    assert client.get(URL, params={"subject_id": "nope"}).status_code == 422
    assert client.get(URL, params={"subject_id": "9" * 24}).status_code == 404
    assert get(client, from_year=2024, to_year=2020).status_code == 422


def test_no_papers_says_so(client, signed_in) -> None:
    body = get(client).json()
    assert body["papers_counted"] == 0
    assert body["enough_data"] is False
    assert body["items"] == []
    assert "No past-paper" in body["message"]


def test_made_up_placeholder_questions_are_not_counted(client, signed_in, db) -> None:
    """D63: a placeholder question carries a year for display only; it is not past-paper history."""
    add_question(db, 2021, T1)
    add_question(db, 2022, T1)
    db.question_versions.update_one(
        {"past_paper.year": 2022}, {"$set": {"seed_set": "placeholder"}}
    )
    body = get(client).json()
    assert body["papers_counted"] == 1
    assert [item["years"] for item in body["items"]] == [[2021]]


def test_thin_data_is_ranked_with_a_warning(client, signed_in, db) -> None:
    for year in (2021, 2022, 2023):
        add_question(db, year, T1)
    body = get(client).json()
    assert body["papers_counted"] == 3
    assert body["enough_data"] is False
    assert "Small inventory" in body["message"]
    assert any("Fewer than 5 papers" in line for line in body["limitations"])
    [item] = body["items"]
    assert item["count"] == 3
    assert item["years"] == [2021, 2022, 2023]
    assert item["rank"] == 1 and item["score"] == 1.0


def test_srs_worked_example_gives_0_6848(client, signed_in, db) -> None:
    """SRS Appendix I.4: papers 2023, 2024, 2025; a topic in 2023 and 2025.
    F = 2/3, R = (1/3 + 1) / (1/3 + 1/2 + 1) = 8/11, H = 0.7 F + 0.3 R = 0.6848."""
    add_question(db, 2023, T1)
    add_question(db, 2024, T2)
    add_question(db, 2025, T1)
    body = get(client).json()
    assert body["enough_data"] is False  # three papers: the small-inventory warning shows
    assert [p["weight"] for p in body["papers"]] == [0.3333, 0.5, 1.0]
    by_name = {i["name"]: i for i in body["items"]}
    assert by_name["Topic 1"]["frequency"] == 0.6667
    assert by_name["Topic 1"]["recency"] == 0.7273
    assert by_name["Topic 1"]["score"] == 0.6848
    assert by_name["Topic 1"]["last_year"] == 2025
    assert body["rule_version"] == "M06-R2"
    assert trends.heat({2023, 2025}, [2023, 2024, 2025]) == 0.6848


def test_ranks_by_frequency_and_recency(client, signed_in, db) -> None:
    for year in range(2019, 2024):  # 5 papers
        add_question(db, year, T1)
    add_question(db, 2019, T2)
    add_question(db, 2020, T2)
    add_question(db, 2022, T3)
    add_question(db, 2023, T3)
    body = get(client).json()
    assert body["enough_data"] is True
    assert [i["name"] for i in body["items"]] == ["Topic 1", "Topic 3", "Topic 2"]
    assert [i["rank"] for i in body["items"]] == [1, 2, 3]
    # Weights 1/5 1/4 1/3 1/2 1 (2019..2023), total 137/60. T3 is in 2022 and 2023:
    # F = 2/5, R = (1/2 + 1) / (137/60) = 90/137.
    expected = 0.7 * 2 / 5 + 0.3 * 90 / 137
    assert body["items"][1]["score"] == pytest.approx(expected, abs=1e-4)


def test_recency_is_inverse_age_not_position(client, signed_in, db) -> None:
    """Papers 2019 and 2025 only: by position the older one would weigh 1/3, by age 1/7."""
    add_question(db, 2019, T1)
    add_question(db, 2025, T2)
    items = {i["name"]: i for i in get(client).json()["items"]}
    assert items["Topic 2"]["recency"] == 0.875  # 1 / (1 + 1/7)
    assert items["Topic 1"]["recency"] == 0.125


def test_equal_scores_are_ordered_by_topic_code(client, signed_in, db) -> None:
    """Two topics in exactly the same papers have the same H and the same count."""
    for year in range(2021, 2026):
        add_question(db, year, T2)
        add_question(db, year, T1)
    body = get(client).json()
    assert [i["score"] for i in body["items"]] == [1.0, 1.0]
    codes = {str(row["_id"]): row["code"] for row in db.topics.find({}, {"code": 1})}
    ordered = [codes[i["topic_id"]] for i in body["items"]]
    assert ordered == sorted(ordered)
    assert [i["rank"] for i in body["items"]] == [1, 2]


def test_order_key_breaks_ties_by_score_then_count_then_code() -> None:
    half = Fraction(1, 2)
    keys = [
        trends.order_key(half, 2, "B", "3"),
        trends.order_key(half, 3, "C", "2"),  # same H, more papers: first
        trends.order_key(Fraction(3, 5), 1, "Z", "9"),  # higher H: before everything
        trends.order_key(half, 2, "A", "4"),  # same H and count: code A before B
    ]
    assert [k[3] for k in sorted(keys)] == ["9", "2", "4", "3"]


def test_empty_inventory_gives_no_ranking(client, signed_in, db) -> None:
    body = get(client).json()
    assert body["items"] == [] and body["papers"] == []


def test_topic_counts_once_per_paper(client, signed_in, db) -> None:
    for year in range(2019, 2024):
        add_question(db, year, T1)
    add_question(db, 2023, T1)
    add_question(db, 2023, T1)
    [item] = get(client).json()["items"]
    assert item["count"] == 5
    assert get(client).json()["questions_counted"] == 7


def test_only_published_questions_of_this_subject(client, signed_in, db) -> None:
    add_question(db, 2021, T1, status="DRAFT")
    add_question(db, 2022, T1, subject=OTHER_SUBJECT)
    db.question_versions.insert_one(  # an ordinary practice question, no past-paper year
        {"status": "PUBLISHED", "subject_id": ObjectId(SUBJECT), "topic_ids": [ObjectId(T1)]}
    )
    assert get(client).json()["papers_counted"] == 0


def test_year_window(client, signed_in, db) -> None:
    for year in range(2018, 2024):
        add_question(db, year, T1)
    body = get(client, from_year=2020, to_year=2022).json()
    assert body["paper_years"] == [2020, 2021, 2022]
    assert body["enough_data"] is False


def test_heat_weights() -> None:
    years = [2020, 2021, 2022, 2023, 2024]
    assert trends.heat(set(years), years) == 1.0
    newest = trends.heat({2024}, years)
    oldest = trends.heat({2020}, years)
    assert newest > oldest
    assert TrendQuery(subject_id=SUBJECT).from_year is None


def test_fixture_shape_is_what_the_seed_and_m06_read() -> None:
    import json
    from pathlib import Path

    path = Path(__file__).parents[2] / "data" / "fixtures" / "past_paper_questions.json"
    for item in json.loads(path.read_text())["questions"]:
        paper = item["past_paper"]
        assert set(paper) == {"year", "question_no"}
        assert isinstance(paper["year"], int) and isinstance(paper["question_no"], int)
