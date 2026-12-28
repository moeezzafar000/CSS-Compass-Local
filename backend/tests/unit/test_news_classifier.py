"""M07 classifier: reading the file, the sorting policy, the fallback and the test maths.

A two-word fake encoder stands in for MiniLM, so nothing is downloaded.
"""

import json

import numpy as np
import pytest

from app.ai import news_classifier
from app.ai.errors import ModelUnavailableError
from app.ai.news_classifier import NOT_RELEVANT, NewsClassifier
from app.config import get_settings
from app.schemas.news import Category
from app.services import news_categories, news_sorting
from scripts.m07_classifier import evaluate

LABELS = ["ECONOMY", "INTERNATIONAL", NOT_RELEVANT]
CUES = ("money", "border", "cricket")


class FakeEncoder:
    model_id = "fake"
    max_tokens = 20

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.array([[float(cue in t.lower()) for cue in CUES] for t in texts], np.float32)


def save(path, **changes):
    fields = {
        "kind": np.array("minilm"),
        "version": np.array("news-test-1"),
        "limit": np.array(0.9),
        "labels": np.array(LABELS),
        "coef": np.eye(3, dtype=np.float32) * 6,
        "intercept": np.zeros(3, np.float32),
        **changes,
    }
    np.savez(path, **fields)
    return path


@pytest.fixture
def classifier(tmp_path):
    return NewsClassifier(save(tmp_path / "m.npz"), FakeEncoder())


def sort_one(classifier, text):
    return news_sorting.sort_with(classifier, [text])[0]


def test_a_sure_answer_becomes_the_suggested_category(classifier) -> None:
    done = sort_one(classifier, "Money markets rise. Traders were pleased")
    assert done.suggestion.category is Category.ECONOMY and done.suggestion.flag is None
    assert done.prediction.confidence > 0.9 and done.classifier_version == "news-test-1"


def test_an_unsure_answer_is_held(classifier) -> None:
    done = sort_one(classifier, "Money at the border. Both cues")
    assert done.suggestion.category is None and done.suggestion.flag == "LOW_CONFIDENCE"


def test_not_relevant_is_held_for_the_admin_not_dropped(classifier) -> None:
    done = sort_one(classifier, "Cricket final. The home side won")
    assert done.suggestion.category is None and done.suggestion.flag == "NOT_RELEVANT"


def test_international_about_pakistan_is_held(classifier) -> None:
    assert sort_one(classifier, "Border talks. In Geneva").suggestion.category is not None
    held = sort_one(classifier, "Border talks. In Pakistan")
    assert held.suggestion.category is None and held.suggestion.flag == "LOW_CONFIDENCE"


def test_the_keyword_rules_keep_pakistan(classifier) -> None:
    text = "Money for CPEC. Indus and Khyber Pakhtunkhwa projects in Balochistan"
    assert sort_one(classifier, text).suggestion.category is Category.PAKISTAN


def test_a_classifier_that_knows_pakistan_decides_alone(tmp_path) -> None:
    path = save(tmp_path / "p.npz", labels=np.array(["ECONOMY", "INTERNATIONAL", "PAKISTAN"]))
    knows = NewsClassifier(path, FakeEncoder())
    abroad = sort_one(knows, "Border talks. Ministers met in Islamabad")
    assert abroad.suggestion.category is Category.INTERNATIONAL
    at_home = sort_one(knows, "Cricket. A quiet day")
    assert at_home.suggestion.category is Category.PAKISTAN and at_home.suggestion.flag is None


def test_a_text_too_long_for_the_encoder_uses_the_rules(classifier) -> None:
    text = "money " * 30
    done = news_sorting.sort_with(classifier, [text, "Money. Rises"])
    assert done[0].prediction is None and done[0].suggestion == news_categories.score(text)
    assert done[1].prediction.label == "ECONOMY"


@pytest.mark.parametrize("bad", [{"kind": np.array("tfidf")}, {"labels": np.array(LABELS[:2])}])
def test_a_file_that_does_not_fit_is_unavailable(tmp_path, bad) -> None:
    with pytest.raises(ModelUnavailableError):
        NewsClassifier(save(tmp_path / "m.npz", **bad), FakeEncoder())


@pytest.fixture
def settings(monkeypatch, tmp_path):
    def apply(enabled: str, path) -> None:
        monkeypatch.setenv("NEWS_CLASSIFIER_ENABLED", enabled)
        monkeypatch.setenv("NEWS_CLASSIFIER_PATH", str(path))
        get_settings.cache_clear()
        news_classifier._load.cache_clear()

    monkeypatch.setattr(news_classifier, "get_encoder", FakeEncoder)
    yield apply
    monkeypatch.undo()
    get_settings.cache_clear()
    news_classifier._load.cache_clear()


def test_off_missing_and_broken_all_fall_back_to_the_rules(settings, tmp_path, monkeypatch) -> None:
    texts = ["Money markets rise. Traders were pleased"]
    rules = [news_sorting.Sorted(news_categories.score(t)) for t in texts]
    good = save(tmp_path / "m.npz")
    settings("false", good)
    assert news_sorting.sort_items(texts) == rules
    settings("true", tmp_path / "missing.npz")
    assert news_sorting.sort_items(texts) == rules
    (tmp_path / "junk.npz").write_bytes(b"not a model")
    settings("true", tmp_path / "junk.npz")
    assert news_sorting.sort_items(texts) == rules
    settings("true", good)
    assert news_sorting.sort_items(texts)[0].suggestion.category is Category.ECONOMY

    def broken(self, texts):
        raise RuntimeError("model fault")

    monkeypatch.setattr(NewsClassifier, "predict", broken)
    assert news_sorting.sort_items(texts) == rules


# ---- the test maths -------------------------------------------------------------------------


def test_measure_counts_by_hand() -> None:
    labels = ["ECONOMY", "ECONOMY", "GOVERNANCE", NOT_RELEVANT, NOT_RELEVANT]
    given = ["ECONOMY", evaluate.HELD, "ECONOMY", NOT_RELEVANT, "GOVERNANCE"]
    result = evaluate.measure(labels, given)
    assert (result["suggested"], result["right"], result["wrong"], result["held"]) == (3, 1, 2, 1)
    assert result["right_of_suggested"] == 0.333 and result["right_of_relevant"] == 0.333
    economy = result["per_category"]["ECONOMY"]
    assert (economy["precision"], economy["recall"], economy["f1"]) == (0.5, 0.5, 0.5)
    assert result["per_category"]["PAKISTAN"]["precision"] is None  # nothing to divide by
    assert result["relevance"]["right"] == 2 and result["relevance"]["precision"] == 0.667


def test_difference_resamples_whole_stories() -> None:
    labels, stories = ["ECONOMY"] * 20, ["one"] * 20
    gain = evaluate.difference(labels, ["ECONOMY"] * 20, [evaluate.HELD] * 20, stories)
    assert gain == {"more_right": 20, "low": 20.0, "high": 20.0}
    mixed = evaluate.difference(
        labels,
        ["ECONOMY"] * 10 + [evaluate.HELD] * 10,
        [evaluate.HELD] * 20,
        list(map(str, range(20))),
    )
    assert mixed["more_right"] == 10 and 0 < mixed["low"] < 10 < mixed["high"]


def test_run_compares_the_shipped_sorting_with_the_rules(classifier) -> None:
    texts = ["Money. Rises", "Border. Clash", "Cricket. Final", "Quiet. Day"]
    test = evaluate.TestSet(
        "t", texts, ["ECONOMY", "INTERNATIONAL", NOT_RELEVANT, NOT_RELEVANT], list("abcd")
    )
    result = evaluate.run(test, classifier)
    assert result["rules"]["suggested"] == 0 and result["model"]["right"] == 2
    assert result["model"]["held"] == 1 and result["difference"]["more_right"] == 2
    json.dumps(result)


def test_the_test_refuses_a_second_run_and_a_changed_file(tmp_path, capsys) -> None:
    out = tmp_path / "results"
    out.mkdir()
    common = ["--work", str(tmp_path), "--labels", "x", "--labels-sha256", "0"]
    assert evaluate.main([*common, "--model-sha256", "0", "--out", str(out)]) == 2
    save(tmp_path / "model.npz")
    with pytest.raises(ValueError, match="not the locked file"):
        evaluate.main([*common, "--model-sha256", "0", "--out", str(tmp_path / "new")])


def test_only_dev_project_items_are_read() -> None:
    head = "title,excerpt,ai_category,story_family,split\n"
    good = evaluate.load_project((head + "A,B,,S1,DEV\nC,D,ECONOMY,S2,DEV\n").encode())
    assert good.labels == [NOT_RELEVANT, "ECONOMY"] and good.texts[0] == "A. B"
    with pytest.raises(ValueError, match="DEV"):
        evaluate.load_project((head + "A,B,,S1,TEST\n").encode())
