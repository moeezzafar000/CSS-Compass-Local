# ruff: noqa: E501 (the sample essay keeps one paragraph per line)
"""Writing checks (FR-051): advisory counts and layout checks, never a mark. Pure."""

from app.services.writing_checks import check_writing, paragraphs, sentences

ESSAY = """Pakistan's energy crisis is a governance problem more than a resource problem, and it can be solved with steady reform of pricing and distribution.

First, circular debt drains the power sector because tariffs do not cover costs.

Second, transmission losses waste a large share of the electricity that plants produce.

Third, the country depends on imported fuel, which makes prices swing with world markets.

Critics say new dams alone would end shortages, but dams take decades to build.

In conclusion, pricing reform, better grids and local fuel together offer a way forward."""


def by_id(result: dict) -> dict:
    return {c["id"]: c for c in result["checks"]}


def test_paragraphs_and_sentences_keep_line_breaks() -> None:
    assert len(paragraphs("One.\n\nTwo.\nThree.")) == 3
    assert sentences("It rained. We stayed in! Did you?") == [
        "It rained.",
        "We stayed in!",
        "Did you?",
    ]


def test_a_structured_essay_passes_the_layout_checks() -> None:
    result = check_writing(ESSAY, "ESSAY", 3000)
    checks = by_id(result)
    assert result["kind"] == "ESSAY" and "mark" not in result
    assert checks["paragraphs"]["status"] == "ok"
    assert checks["introduction"]["value"] == "Found"
    assert checks["conclusion"]["value"] == "Found"
    assert checks["sentences"]["status"] == "ok"
    assert checks["length"]["status"] == "advise"  # far under 60% of 3000 words
    assert result["outline"] and result["method"]


def test_length_against_the_limit() -> None:
    text = " ".join(["word"] * 90)
    assert by_id(check_writing(text, "DESCRIPTIVE", 100))["length"]["status"] == "ok"
    over = by_id(check_writing(text, "DESCRIPTIVE", 80))["length"]
    assert over["status"] == "advise" and "Over the limit by 10" in over["detail"]
    assert by_id(check_writing(text, "DESCRIPTIVE", None))["length"]["status"] == "info"


def test_one_block_has_no_introduction_or_conclusion() -> None:
    checks = by_id(check_writing("A single paragraph answer that says a few things.", "ESSAY", 50))
    assert checks["introduction"]["status"] == "advise"
    assert checks["conclusion"]["status"] == "advise"
    assert checks["paragraphs"]["status"] == "advise"


def test_long_sentences_and_repeated_words_are_flagged() -> None:
    long_sentence = " ".join(["important"] * 3 + ["policy"] * 45) + "."
    checks = by_id(check_writing(long_sentence, "DESCRIPTIVE", 400))
    assert checks["sentences"]["status"] == "advise"
    assert checks["repetition"]["status"] == "advise" and "policy" in checks["repetition"]["value"]


def test_precis_checks_title_ratio_and_copying() -> None:
    passage = " ".join(f"word{i}" for i in range(150)) + "."
    copied = " ".join(f"word{i}" for i in range(10, 22))
    answer = f"The Central Idea\n{copied} and then more of my own words follow here."
    result = check_writing(answer, "PRECIS", 100, prompt=passage)
    checks = by_id(result)
    assert result["kind"] == "PRECIS" and "introduction" not in checks
    assert checks["title"]["value"] == "Found"
    assert checks["copied"]["value"] == "1" and checks["copied"]["status"] == "advise"
    assert checks["precis_ratio"]["status"] == "advise"  # about 15% of the passage


def test_precis_without_title_or_copying() -> None:
    passage = " ".join(f"word{i}" for i in range(90)) + "."
    answer = " ".join(["mine"] * 30) + "."
    checks = by_id(check_writing(answer, "PRECIS", 100, prompt=passage))
    assert checks["title"]["status"] == "advise"
    assert checks["copied"]["status"] == "ok"
    assert checks["precis_ratio"]["status"] == "ok"  # 30 of 90 words
