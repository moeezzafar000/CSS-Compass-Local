from bson import ObjectId

from app.services.mock_papers import compose
from app.services.retrieval import title_key
from app.services.semantic_evaluation import claim_cautions


def test_flags():
    event = "1940 Lahore session"
    correct = "The Muslim League met in Lahore in 1940."
    wrong = "The Muslim League met in Lahore in 1957."
    assert claim_cautions(event, correct, [correct]) == []
    assert "event_conflict" in claim_cautions(event, wrong, [wrong])
    assert "event_conflict" in claim_cautions(
        event, correct, [correct, "The League never met at Lahore."]
    )
    assert "missing_context" in claim_cautions(event, "The year was 1940.", [])
    assert "mention_only" in claim_cautions("Economic growth", "Growth is important.", [])
    assert "opposite_claim" in claim_cautions(
        "Bicameral legislature", "", ["The constitution abolished the bicameral legislature."]
    )
    assert "direction" in claim_cautions(
        "Lower export demand", "", ["A slowdown boosts textile exports."]
    )


def test_normalised_title():
    assert title_key("  Précis — a TEST! ") == title_key("precis a test")


def test_precis_weights():
    def question(kind, marks):
        return {"question_id": ObjectId(), "version": 1, "type": kind, "max_mark": marks}

    objective = [question("MCQ", 1) for _ in range(20)]
    # A paper of identical précis tasks cannot satisfy the composition blueprint.
    repeated = objective + [question("PRECIS", 10) for _ in range(8)]
    assert not compose({"code": "ENG-PC"}, repeated, {}).layout["full_size"]
    pool = objective + [question("PRECIS", 20), question("COMPREHENSION", 20)]
    pool += [question("DESCRIPTIVE", 10) for _ in range(4)]
    for _ in range(4):
        extra = pool + [question("PRECIS", 20)]
        picked = compose({"code": "ENG-PC"}, extra, {})
        assert [q["type"] for q in picked.questions[20:22]] == ["PRECIS", "COMPREHENSION"]
        assert picked.layout["full_size"]
    lay = compose({"code": "ENG-PC"}, pool, {}).layout
    assert lay["full_size"] and lay["total_marks"] == 100 and lay["total_minutes"] == 180
    assert lay["sections"][0]["minutes"] == 30
    pool[-1]["max_mark"] = 5
    assert not compose({"code": "ENG-PC"}, pool, {}).layout["full_size"]
