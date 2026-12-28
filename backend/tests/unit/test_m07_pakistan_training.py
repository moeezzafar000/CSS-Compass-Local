"""PLAN-2 data rules, on invented rows only."""

import json

import numpy as np
import pytest

pytest.importorskip("sklearn")

from scripts.m07_classifier import evaluate_pakistan, pakistan, train_more, train_pakistan  # noqa: E402
from scripts.m07_classifier.data import NOT_RELEVANT, Example  # noqa: E402


def item(key: str, text: str, year: str = "2020-05") -> Example:
    return Example(key, "pakistan", text, f"{text}. Something.", "", year)


def test_headlines_reads_both_column_orders_and_skips_rows_without_an_excerpt(tmp_path) -> None:
    path = tmp_path / "h.csv"
    path.write_text(
        "Story Heading,Story Excerpt,Timestamp,Section\n"
        'Canal opens,Water flows again.,"01 Jan, 2020 09:55pm",Pakistan\n'
        'World,Talks resume,Two sides meet.,"02 Feb, 2021 09:41am"\n'
        'No excerpt,https://example.com/a,"01 Jan, 2020 09:55pm",Business\n'
        "World,Bad date,Two sides meet.,a day ago\n",
        encoding="utf-8",
    )
    rows = pakistan.read_headlines(path)
    assert [(s, e.title, e.year) for s, e in rows] == [
        ("Pakistan", "Canal opens", "2020-01"),
        ("World", "Talks resume", "2021-02"),
    ]


def test_nyt_uses_the_subtopic_before_the_topic_and_leaves_out_the_rest(tmp_path) -> None:
    path = tmp_path / "n.csv"
    path.write_text(
        "id,year,majortopic,subtopic,title,summary\n"
        "1,1999,12,1204,Court rules,judges\n"
        "2,1999,12,1201,Prison plan,jails\n"
        "3,1999,29,2900,Final game,baseball\n",
        encoding="latin-1",
    )
    assert {e.key: e.label for e in pakistan.read_nyt(path)} == {
        "N1": "GOVERNANCE",
        "N3": NOT_RELEVANT,
    }


def test_wikipedia_conflict_lines_about_pakistan() -> None:
    heading = "armed conflicts and attacks"
    assert pakistan.wiki_label(heading, "A bomb explodes in Quetta, Pakistan.") == "PAKISTAN"
    assert pakistan.wiki_label(heading, "India and Pakistan exchange fire.") is None
    assert pakistan.wiki_label(heading, "Fighting in Sudan.") == "INTERNATIONAL"
    assert pakistan.wiki_label("law and crime", "A court rules.") is None


def test_wikipedia_lines_lose_their_markup(tmp_path) -> None:
    line = "*[[Pakistan|The country]] signs a ''trade'' deal today. [https://example.com (News)]"
    assert pakistan.wiki_text(line) == "The country signs a trade deal today."
    page = {
        "title": "Portal:Current events/2020 May 1",
        "revid": 7,
        "text": f"'''Business and economy'''\n{line}\n* a line with no source",
    }
    path = tmp_path / "w.jsonl"
    path.write_text(json.dumps(page) + "\n")
    (only,) = pakistan.read_wikipedia(path)
    assert (only.label, only.year) == ("ECONOMY", "2020")


def test_test_items_are_later_and_never_repeat_an_earlier_story() -> None:
    words = ["canal", "bridge", "school", "wheat", "court", "harbour", "glacier", "budget"]
    early = [item(f"P{i}", f"{w} news item number {w}") for i, w in enumerate(words)]
    repeat = item("P90", early[0].title, "2021-02")
    fresh = item("P91", "Completely different railway story", "2021-02")
    test, rest = pakistan.draw_test([*early, repeat, fresh])
    assert [e.key for e in test] == ["P91"]
    assert rest == early


def test_folds_keep_a_story_together() -> None:
    fold = train_pakistan.folds([1, 1, 2, 3, 4, 5, 5, 6])
    assert fold[0] == fold[1] and fold[5] == fold[6]
    assert len(set(fold)) == train_pakistan.FOLDS


def test_a_tie_keeps_the_simpler_option() -> None:
    old = {"macro_f1": 0.600}
    assert not train_pakistan.better({"macro_f1": 0.604}, old)
    assert train_pakistan.better({"macro_f1": 0.606}, old)


def test_pakistani_words_hold_only_international_answers() -> None:
    texts = ["Karachi port talks", "Karachi port talks", "Paris talks"]
    given = np.array(["INTERNATIONAL", "ECONOMY", "INTERNATIONAL"])
    assert train_pakistan.held_for_pakistan(texts, given).tolist() == [True, False, False]


def test_labels_must_be_complete_and_in_order() -> None:
    assert evaluate_pakistan.read_labels("LABELS-150 1E 2P 3N", 3) == [
        "ECONOMY",
        "PAKISTAN",
        NOT_RELEVANT,
    ]
    for text in ("LABELS-150 1E 2? 3N", "LABELS-150 1E 3N", "LABELS-150 1E 2P"):
        with pytest.raises(ValueError):
            evaluate_pakistan.read_labels(text, 3)


def test_the_second_model_must_win_clearly_and_be_right_often() -> None:
    labels = ["PAKISTAN"] * 20
    groups = [str(i) for i in range(20)]
    held, right = ["HELD"] * 20, ["PAKISTAN"] * 20
    answers = {"rules": held, "first": held, "second": right}
    assert evaluate_pakistan.compare(labels, answers, groups)["replace_first"] is True
    answers["second"] = ["PAKISTAN"] * 12 + ["ECONOMY"] * 8
    assert evaluate_pakistan.compare(labels, answers, groups)["replace_first"] is False
    answers["second"] = held
    assert evaluate_pakistan.compare(labels, answers, groups)["replace_first"] is False


def test_a_third_model_is_compared_with_the_second() -> None:
    labels = ["PAKISTAN"] * 20
    held, right = ["HELD"] * 20, ["PAKISTAN"] * 20
    answers = {"rules": held, "first": held, "second": right, "third": right}
    result = evaluate_pakistan.compare(labels, answers, [str(i) for i in range(20)])
    assert result["third_minus_second"]["more_right"] == 0 and result["replace_second"] is False
    assert result["third_minus_rules"]["more_right"] == 20


def test_more_items_never_repeat_a_used_story() -> None:
    words = ["canal", "bridge", "school", "wheat", "court", "harbour", "glacier", "budget"]
    items = [item(f"P{i}", f"{w} news item number {w}") for i, w in enumerate(words)]
    used = [item("P90", items[0].title)]
    answers = ["PAKISTAN", "PAKISTAN"] + ["ECONOMY"] * 6
    first, rest = pakistan.draw_more(items, used, answers, 3, {"PAKISTAN": 5})
    keys = [e.key for e in first + rest]
    assert len(first) == 3 and "P0" not in keys and len(keys) == len(set(keys))
    assert {e.key for e in rest} <= {"P1"}


def test_each_item_is_answered_by_a_model_that_did_not_see_it() -> None:
    x = np.eye(2)[[0, 1] * 25]
    y = np.array(["ECONOMY", "PAKISTAN"] * 25)
    fold = np.arange(50) % 5
    y[0] = "GOVERNANCE"  # known to one item only, so its own fold cannot answer it
    given, confidence = train_more.out_of_fold(x, y, np.ones(50), fold, 1.0)
    assert given[0] != "GOVERNANCE" and (confidence > 0).all()
