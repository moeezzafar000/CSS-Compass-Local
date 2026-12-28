"""The M04 seed gives student1 the section 5 worked example; running it twice is safe."""

import pytest

from scripts.seed_recommendations import _id, seed
from tests.api.test_recommendations import WORKED_RESULT, summary
from tests.conftest import EMAIL
from tests.factories.learning import T1, T2, T3, T4, A

URL = "/api/v1/me/recommendations"
# The factory names topics and resources with other ids; map them to the seed's ids.
SEED_IDS = {
    **{T: str(_id(2, n)) for n, T in enumerate((T1, T2, T3, T4), start=1)},
    **{A[n]: str(_id(3, n)) for n in range(1, 8)},
}
EXPECTED = [
    (
        SEED_IDS[topic],
        reason,
        label,
        count,
        [(SEED_IDS[resource], rank) for resource, rank in resources],
    )
    for topic, reason, label, count, resources in WORKED_RESULT
]


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in ("attempts", "evaluations", "subjects", "topics", "activity_events"):
        db.drop_collection(name)


def test_seed_reproduces_the_worked_example_and_is_idempotent(private_result, client, db, signed_in) -> None:
    user_id = db.users.find_one({"email_normalized": EMAIL})["_id"]
    assert seed(EMAIL) == 12  # Q1 has two marks, so the example has 12 attempts
    assert seed(EMAIL) == 12  # running again replaces the same rows
    assert db.attempts.count_documents({"user_id": user_id}) == 12
    assert db.evaluations.count_documents({"user_id": user_id}) == 12
    assert db.activity_events.count_documents({"user_id": user_id}) == 2
    assert db.resources.count_documents({"status": "PUBLISHED"}) == 7

    assert summary(private_result(client.get(URL).json())) == EXPECTED


def test_seed_refuses_real_looking_accounts(db) -> None:
    with pytest.raises(SystemExit):
        seed("student1@example.com")
    with pytest.raises(SystemExit):
        seed("nobody@example.test")  # not registered
