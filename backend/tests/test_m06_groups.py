"""D43: the M06 check for grouping past-paper questions and suggesting topics.

Made-up papers and a model-free encoder: these tests check the tool and its rule, not the
quality of either method. Nothing here is a result.
"""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.m06_groups import run
from scripts.m06_groups.core import average_linkage, pair_scores, pairs, parse_questions
from tests.m08_samples import BagOfWordsEncoder


def _paper(subject: str, year: int, topics: list[str], lines: list[str]) -> dict:
    body = "Made-up summary.\n\n" + "\n".join(
        f"- **Question {i}** (20 marks): {text}" for i, text in enumerate(lines, 2)
    )
    return {
        "key": f"PAPER-{subject}-{year}",
        "type": "PAPER",
        "subject": subject,
        "topics": topics,
        "year": year,
        "title": f"{subject} {year}",
        "body_markdown": body,
    }


PAPERS = [
    _paper("CA", 2020, ["CA-02", "CA-05"], ["Kashmir dispute with India", "Paris climate deal"]),
    _paper("CA", 2021, ["CA-02", "CA-05"], ["Kashmir talks with India", "Climate deal at Paris"]),
    _paper("PA", 2020, ["PA-04", "PA-06"], ["Indus water treaty", "Energy shortages and dams"]),
    _paper("PA", 2021, ["PA-04", "PA-06"], ["Water treaty on the Indus", "Dams and energy"]),
]
TOPICS = {
    "CA-2020-Q2": "CA-02",
    "CA-2020-Q3": "CA-05",
    "CA-2021-Q2": "CA-02",
    "CA-2021-Q3": "CA-05",
    "PA-2020-Q2": "PA-04;PA-06",
    "PA-2020-Q3": "PA-06",
    "PA-2021-Q2": "PA-04;PA-06",
    "PA-2021-Q3": "PA-06",
}
GROUPS = {
    "CA-kashmir": "CA-2020-Q2;CA-2021-Q2",
    "CA-climate": "CA-2020-Q3;CA-2021-Q3",
    "PA-indus": "PA-2020-Q2;PA-2021-Q2",
    "PA-energy": "PA-2020-Q3;PA-2021-Q3",
}


def _inputs(tmp_path: Path, topics: dict[str, str] = TOPICS) -> dict[str, Path]:
    paths = {
        "papers": tmp_path / "papers.json",
        "notes": tmp_path / "notes.json",
        "labels": tmp_path / "topic_labels.csv",
        "groups": tmp_path / "groups.csv",
    }
    paths["papers"].write_text(json.dumps({"resources": PAPERS}), encoding="utf-8")
    notes = [{"key": "N1", "title": "Water and dams", "topics": ["PA-06"]}]
    paths["notes"].write_text(json.dumps({"resources": notes}), encoding="utf-8")
    for name, header, rows in (
        ("labels", ["question_id", "topics"], topics.items()),
        ("groups", ["group_id", "question_ids"], GROUPS.items()),
    ):
        with paths[name].open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
    return paths


def _argv(paths: dict[str, Path], out: Path) -> list[str]:
    argv = [f"--{name}={path}" for name, path in paths.items()]
    return [*argv, f"--out={out}"]


def test_question_lines_are_read_from_a_paper_body() -> None:
    questions = parse_questions(PAPERS[0])
    assert [(q.question_id, q.number, q.text) for q in questions] == [
        ("CA-2020-Q2", 2, "Kashmir dispute with India"),
        ("CA-2020-Q3", 3, "Paris climate deal"),
    ]
    assert questions[0].paper_topics == ("CA-02", "CA-05")


def test_average_linkage_merges_only_above_the_threshold() -> None:
    sims = np.array(
        [[1, 0.9, 0.1, 0.1], [0.9, 1, 0.2, 0.1], [0.1, 0.2, 1, 0.8], [0.1, 0.1, 0.8, 1]]
    )
    assert average_linkage(sims, 0.5) == [[0, 1], [2, 3]]
    assert average_linkage(sims, 0.95) == [[0], [1], [2], [3]]
    assert average_linkage(sims, 0.0) == [[0, 1, 2, 3]]


def test_pairwise_scores_count_shared_pairs() -> None:
    gold = pairs([["a", "b", "c"]])  # 3 pairs
    scores = pair_scores(pairs([["a", "b"], ["c", "d"]]), gold)
    assert (scores["true_pairs"], scores["precision"], scores["recall"]) == (1, 0.5, 0.3333)
    assert pair_scores(set(), gold)["f1"] == 0.0


def _test(topics: tuple[float, float], groups: tuple[float, float, float]) -> dict:
    ai_topics, base_topics = topics
    ai_f1, base_f1, ai_precision = groups
    return {
        "minilm": {
            "topics": {"agreement": ai_topics},
            "groups": {"f1": ai_f1, "precision": ai_precision},
        },
        "tfidf": {"topics": {"agreement": base_topics}, "groups": {"f1": base_f1}},
    }


def test_a_feature_enters_the_app_only_if_it_clearly_beats_the_baseline() -> None:
    passed = run.verdict(_test((0.70, 0.60), (0.50, 0.40, 0.60)))
    assert passed["topics_enter_app"] and passed["groups_enter_app"]
    low = run.verdict(_test((0.56, 0.46), (0.32, 0.28, 0.62)))  # below the floor; gain 0.04
    assert not low["topics_enter_app"] and not low["groups_enter_app"]
    imprecise = run.verdict(_test((0.70, 0.70), (0.60, 0.40, 0.40)))
    assert not imprecise["topics_enter_app"] and not imprecise["groups_enter_app"]


def test_the_command_tunes_on_ca_and_scores_pa_once(tmp_path, capsys) -> None:
    paths = _inputs(tmp_path)
    out = tmp_path / "run"
    assert run.main(_argv(paths, out), encoder=BagOfWordsEncoder()) == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["tuning_subject"], manifest["test_subject"]) == ("CA", "PA")
    assert manifest["counts"] == {"CA": 4, "PA": 4}
    assert manifest["notice"].startswith("AGREEMENT WITH AI LABELS")
    for method in run.METHODS:
        tuned = manifest["tuning"][method]
        assert tuned["profile"] in run.PROFILES
        assert [g["threshold"] for g in tuned["grid"]] == list(run.GRIDS[method])
        assert manifest["test"][method]["topics"]["n"] == 4
    assert set(manifest["verdict"]) == {
        "topic_gain",
        "topics_enter_app",
        "group_gain",
        "groups_enter_app",
    }
    with (out / "topic_detail.csv").open(encoding="utf-8", newline="") as handle:
        detail = list(csv.DictReader(handle))
    assert {r["question_id"][:2] for r in detail} == {"PA"}  # only the test subject
    assert "Verdict:" in capsys.readouterr().out
    assert run.main(_argv(paths, out), encoder=BagOfWordsEncoder()) == 2  # never overwritten


@pytest.mark.parametrize(
    "topics, message",
    [
        ({k: v for k, v in TOPICS.items() if k != "PA-2021-Q3"}, "cover every question"),
        ({**TOPICS, "PA-2021-Q3": "CA-01"}, "label not in subject"),
    ],
)
def test_bad_labels_stop_the_run(tmp_path, capsys, topics, message) -> None:
    out = tmp_path / "run"
    assert run.main(_argv(_inputs(tmp_path, topics), out), encoder=BagOfWordsEncoder()) == 2
    assert message in capsys.readouterr().err
    assert not out.exists()
