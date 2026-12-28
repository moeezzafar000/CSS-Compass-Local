"""The M07 training tools, on invented items only. No dataset, no model download."""

import csv
import json

import numpy as np
import pytest

pytest.importorskip("sklearn")

from scripts.m07_classifier import data, train  # noqa: E402

WORDS = {
    "ECONOMY": "inflation budget exports tax prices bank",
    "ENVIRONMENT": "climate forest river pollution wildlife smog",
    "SCIENCE_TECH": "satellite software research laboratory robot physics",
    "GOVERNANCE": "parliament election court minister law reform",
    "INTERNATIONAL": "treaty embassy ceasefire border troops summit",
    data.NOT_RELEVANT: "cricket singer recipe fashion holiday movie",
}
SECTION = {
    "ECONOMY": "BUSINESS",
    "ENVIRONMENT": "GREEN",
    "SCIENCE_TECH": "TECH",
    "GOVERNANCE": "POLITICS",
    "INTERNATIONAL": "WORLD NEWS",
    data.NOT_RELEVANT: "SPORTS",
}
TOPIC = {
    "ECONOMY": ("economy, business and finance", "economy"),
    "ENVIRONMENT": ("environment", "nature"),
    "SCIENCE_TECH": ("science and technology", "natural science"),
    "GOVERNANCE": ("politics", "election"),
    "INTERNATIONAL": ("politics", "international relations"),
    data.NOT_RELEVANT: ("sport", "competition discipline"),
}


def body(label: str, number: int, source: str) -> tuple[str, str]:
    words = WORDS[label].split()
    a, b, c = (words[(number * step + step) % 6] for step in (1, 2, 5))
    return f"{a} {b} {source}{number}x", f"{c} {a} {source}{number}y {source}{number}z"


@pytest.fixture
def files(tmp_path):
    huffpost, mnds = tmp_path / "h.json", tmp_path / "m.csv"
    rows = []
    for label, section in SECTION.items():
        for n in range(30):
            title, text = body(label, n, "h")
            rows.append(
                {
                    "category": section,
                    "headline": title,
                    "short_description": text,
                    "date": "2015-01-01",
                }
            )
    rows.append({**rows[0], "category": "IMPACT"})  # a section with no good match
    rows.append({**rows[0], "short_description": ""})  # nothing to read after the title
    huffpost.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    with mnds.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "title", "content", "category_level_1", "category_level_2"])
        for label, topics in TOPIC.items():
            for n in range(30):
                writer.writerow(["2019-01-01", *body(label, n, "m"), *topics])
        writer.writerow(["2019-01-01", "A title", "A text", "health", "disease"])
    return huffpost, mnds


def test_labels_map_as_the_plan_says() -> None:
    assert data.HUFFPOST["WORLD NEWS"] == "INTERNATIONAL"
    assert "IMPACT" not in data.HUFFPOST and "ARTS" not in data.HUFFPOST
    assert data.mnds_label("politics", "international relations") == "INTERNATIONAL"
    assert data.mnds_label("Politics", "election") == "GOVERNANCE"
    assert data.mnds_label("crime, law and justice", "crime") == data.NOT_RELEVANT
    assert data.mnds_label("crime, law and justice", "judiciary") == "GOVERNANCE"
    assert data.mnds_label("health", "disease") is None
    assert "PAKISTAN" not in set(data.HUFFPOST.values()) | set(data.MNDS_LEVEL_1.values())


def test_unmapped_and_empty_items_are_left_out(files) -> None:
    assert len(data.read_huffpost(files[0])) == 180
    assert len(data.read_huffpost(files[0], cap=5)) == 30
    assert len(data.read_mnds(files[1])) == 180


def test_near_duplicates_share_a_group_and_never_cross_the_split() -> None:
    def make(key: str, title: str, text: str) -> data.Example:
        return data.Example(key, "mnds", title, f"{title}. {text}", "ECONOMY", "2019")

    examples = [
        make("a", "Bank raises rates", "Inflation remained high during autumn quarter."),
        make("b", "BANK raises rates!", "Entirely different wording follows underneath."),
        make("c", "Rates raised by bank", "Inflation remained high during autumn quarter."),
        make("d", "Forest fire contained", "Crews worked overnight near villages."),
    ]
    groups = data.group(examples)
    assert groups[0] == groups[1] == groups[2] != groups[3]
    held_out = data.in_test(examples, groups)
    assert held_out[0] == held_out[1] == held_out[2]


def test_limit_is_the_lowest_with_four_in_five_right() -> None:
    truth = np.array(["ECONOMY"] * 5 + [data.NOT_RELEVANT] * 2)
    given = np.array(["ECONOMY"] * 7)
    confidence = np.array([0.9, 0.9, 0.9, 0.9, 0.9, 0.32, 0.52])
    assert train.pick_limit(truth, given, confidence) == 0.35  # 5 of 6 right from here
    assert train.pick_limit(truth[5:], given[5:], confidence[5:]) == 0.90  # never reached


def test_minilm_must_win_by_the_margin() -> None:
    tfidf = {"which": "tfidf", "macro_f1": 0.60}
    assert train.winner(tfidf, {"which": "minilm", "macro_f1": 0.61})["which"] == "tfidf"
    assert train.winner(tfidf, {"which": "minilm", "macro_f1": 0.63})["which"] == "minilm"


def test_training_runs_end_to_end_on_development_items(files, tmp_path, monkeypatch) -> None:
    work = tmp_path / "work"
    work.mkdir()
    summary = train.prepare(*files, work)
    dev, dev_groups = train.read_examples(work / "dev.jsonl")
    test, test_groups = train.read_examples(work / "test.jsonl")
    assert len(dev) + len(test) == summary["items"] == 360
    assert test and not set(dev_groups) & set(test_groups)

    (work / "test.jsonl").unlink()  # choosing must work without the test part
    result = train.candidate(work, "tfidf")
    assert result["items"] == len(dev) and result["macro_f1"] > 0.9
    (work / "candidate_minilm.json").write_text(json.dumps({**result, "which": "minilm"}))
    chosen = train.choose(work)
    assert chosen["which"] == "tfidf" and chosen["trained_on"] == len(dev)
    with np.load(work / "model.npz", allow_pickle=False) as saved:
        assert sorted(saved["labels"]) == sorted(WORDS)
        assert saved["coef"].shape == (6, len(saved["terms"]))
