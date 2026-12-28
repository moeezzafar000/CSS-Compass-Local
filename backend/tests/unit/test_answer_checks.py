"""M05 input checks (RSK-02): keyword lists, repetition and stuffing are unsupported input."""

from app.ai.text_windows import analyse
from app.schemas.rubrics import Concept
from app.services.answer_checks import CheckLimits, check

CONCEPTS = [
    Concept(id="c1", description="Demand for states", aliases=["separate homeland"], weight=1),
    Concept(id="c2", description="Self-determination", aliases=["self-determination"], weight=1),
]
LIMITS = CheckLimits()
PROSE = (
    "In 1940 the Muslim League met at Lahore and asked for a separate homeland. The demand "
    "moved Muslim politics away from safeguards and towards self-determination, and it gave "
    "the movement a goal that ordinary people could support in the following years."
)


def codes(text: str) -> tuple[set[str], set[str]]:
    blocking, notes = check(text, analyse(text) if text.strip() else None, CONCEPTS, LIMITS)
    return {f.code for f in blocking}, {f.code for f in notes}


def test_ordinary_prose_passes() -> None:
    assert codes(PROSE) == (set(), set())


def test_blank_and_overlong_answers_are_blocked() -> None:
    assert codes("   \n ")[0] == {"empty"}
    assert codes("word " * 5000)[0] == {"too_long"}


def test_a_keyword_list_is_not_prose() -> None:
    assert "not_prose" in codes("separate homeland self-determination Lahore 1940 goal")[0]


def test_heavy_word_repetition_is_blocked() -> None:
    text = (
        "Politics changed politics and politics changed leaders and leaders changed politics. " * 3
    )
    assert "repetitive" in codes(text)[0]


def test_short_answers_are_noted_not_blocked() -> None:
    assert codes("The League demanded a separate homeland in 1940.") == (set(), {"short_answer"})


def test_sentence_alias_does_not_turn_connected_prose_into_stuffing() -> None:
    concepts = [
        Concept(
            id="c",
            description="Example",
            aliases=[s + "." for s in PROSE.rstrip(".").split(". ")],
            weight=1,
        )
    ]
    assert check(PROSE, analyse(PROSE), concepts, LIMITS) == ([], [])
    repeated = (PROSE + " ") * 3
    assert check(repeated, analyse(repeated), concepts, LIMITS)[0]


def test_script_warning_is_distinct_from_keyword_list() -> None:
    assert codes("یہ ایک تحریری جواب ہے۔")[0] == {"unsupported_script"}
