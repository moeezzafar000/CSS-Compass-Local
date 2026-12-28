"""The known wrong facts listed in the demo rubrics (decision D37). No model needed."""

import pytest

from app.schemas.rubrics import Concept
from app.services.semantic_evaluation import _phrase_pattern
from tests.m05_samples import answer_cases, fixture_rubric

KEYS = ["PA-DESC-1", "PA-DESC-2", "PA-DESC-3", "CA-DESC-1", "CA-DESC-2", "CA-DESC-3"]


@pytest.mark.parametrize("key", KEYS)
def test_wrong_facts_are_valid_and_never_match_a_good_answer(key) -> None:
    body = fixture_rubric(key)
    rules = [r for c in body["concepts"] for r in Concept.model_validate(c).caution_rules]
    assert rules and len({r.id for r in rules}) == len(rules)
    good = [body["model_answer"]]
    good += [c["answer"] for c in answer_cases() if c["rubric"] == key and c["kind"] == "good"]
    for rule in rules:
        assert not any(_phrase_pattern(rule.phrase).search(text) for text in good), rule.phrase
