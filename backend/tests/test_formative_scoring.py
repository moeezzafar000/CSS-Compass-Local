"""Behavioural tests, not a measure of accuracy against examiner scores."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import assessment_engine, assessment_rules, practice_marks, results


def test_rubric_weights_and_conflict():
    def point(weight, status, cautions=()):
        return SimpleNamespace(weight=weight, status=status, caution_rule_ids=cautions)

    result = SimpleNamespace(concepts=[
        point(3, "detected"), point(1, "uncertain"), point(1, "detected", ["conflict"])
    ])
    assert practice_marks.rubric_score(result, 20)[0] == 12
    assert practice_marks.rubric_score(result, 7)[0] == 4.2


def test_choice_total_excludes_only_unselected_questions(monkeypatch):
    items = [{"question_id": "a", "mark": 14.5}, {"question_id": "b", "mark": None}]
    monkeypatch.setattr(assessment_rules, "grade_attempt", lambda *_: items)
    attempt = {"_id": 1, "user_id": 2, "paper": {"sections": [
        {"compulsory": False, "question_ids": ["a", "b"], "attempt": 1}]},
        "responses": [{"question_id": "a", "answer_text": "Answer"}]}
    now = datetime.now(timezone.utc)
    assert assessment_engine.build_evaluation(attempt, now)["overall_mark"] == 14.5
    attempt["responses"] = []
    assert assessment_engine.build_evaluation(attempt, now)["overall_mark"] is None


@pytest.mark.semantic
def test_real_model_grades_open_answers(monkeypatch):
    pytest.importorskip("sentence_transformers")
    from app.ai.encoder import MiniLMEncoder

    encoder = MiniLMEncoder()
    monkeypatch.setattr(practice_marks, "get_encoder", lambda: encoder)
    monkeypatch.setattr("app.services.assessment_semantic.get_settings",
                        lambda: SimpleNamespace(semantic_model_enabled=True))
    question = "Discuss how Pakistan could improve its exports and reduce its debt."
    snapshot = dict(question_id="1", type="DESCRIPTIVE", practice_only=True,
                    prompt=question, max_mark=20, rubric_state="NOT_APPLICABLE")
    strong = ("Pakistan can increase textile exports by improving productivity and quality. "
              "For example, reliable electricity reduces production costs for exporters. "
              "Higher export earnings bring foreign currency, so Pakistan needs fewer loans to service its debt.")
    weak = "Pakistan needs to improve exports."
    unrelated = "The orchestra rehearsed in a concert hall and the musicians played violins."
    marks = []
    for answer in (strong, weak, unrelated, question, "exports debt " * 16):
        response = {"answer_text": answer}
        item = assessment_rules.grade_item(snapshot, response, final_try=True)
        assert item["item_status"] == "WRITING_ESTIMATE", item
        assert 0 <= item["mark"] <= 20
        marks.append(item["mark"])
        parsed = results._item(item, snapshot, response)
        assert parsed.feedback
    print("Open writing sample scores:", marks)
    assert 16 >= marks[0] > marks[1] > 0
    assert marks[1] <= 5
    assert marks[2:] == [0, 0, 0]
