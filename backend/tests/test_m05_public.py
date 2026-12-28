"""The public-dataset test of M05 matching, on invented answers and a model-free encoder.
Nothing here is a result."""

import json
import math

import numpy as np
import pytest

from scripts.m05_public import prepare, run
from tests.m08_samples import BagOfWordsEncoder

pytest.importorskip("sklearn", reason="needs the experiments group (scikit-learn)")


def _mohler(answer_id, question, answer, mark, half=1):
    return {
        "id": answer_id,
        "question": question,
        "instructor_answer": "A stack removes the newest item first.",
        "student_answer": answer,
        "score_grader_1": mark * half,
        "score_grader_2": mark * half,
        "score_avg": mark,
    }


def test_scientsbank_labels_and_question_ids():
    raw = [
        {"id": "EM.1.10.1", "reference_answer": "a", "student_answer": "x", "label": 0},
        {"id": "EM.1.11.1", "reference_answer": "b", "student_answer": "y", "label": 2},
        {"id": "EM.1.12.1", "reference_answer": "a", "student_answer": "z", "label": 1},
    ]
    rows = prepare.scientsbank_rows("train", raw)
    assert [r["value"] for r in rows] == [2, 1, 0]
    assert [r["question"] for r in rows] == ["EM.1", "EM.1#2", "EM.1"]


def test_mohler_split_marks_and_repeated_questions():
    raw = [
        _mohler("E01.Q01.A00", "What is a stack?", "x", 4.0),
        _mohler("E02.Q01.A00", "What is a  STACK", "x", 3.5),
        _mohler("E02.Q02.A00", "What is a queue?", "x", 1.5),
        _mohler("E12.Q01.A00", "What is a tree?", "x", 5.0, half=2),
    ]
    dev, test, dropped = prepare.mohler_rows(raw)
    assert [r["id"] for r in dev] == ["E01.Q01.A00"]
    assert dropped == ["E02.Q01"]
    assert [(r["id"], r["value"]) for r in test] == [("E02.Q02.A00", 0), ("E12.Q01.A00", 2)]
    assert test[1]["marker1"] == 5.0  # the exam's 0 to 10 mark, halved


@pytest.mark.parametrize(("mark", "value"), [(5, 2), (4, 2), (3.9, 1), (2, 1), (1.9, 0), (0, 0)])
def test_mohler_value(mark, value):
    assert prepare.mohler_value(mark) == value


def test_weighted_ranks_equal_the_ranks_of_repeated_values():
    rng = np.random.default_rng(1)
    a, b = rng.integers(0, 6, 40).astype(float), rng.integers(0, 6, 40).astype(float)
    positive, times = rng.random(40) > 0.5, rng.integers(0, 4, 40)
    repeat = np.repeat(np.arange(40), times)
    ones = np.ones(len(repeat))
    weights = times.astype(float)
    assert run.spearman(a, b, weights) == pytest.approx(run.spearman(a[repeat], b[repeat], ones))
    assert run.auc(a, positive, weights) == pytest.approx(
        run.auc(a[repeat], positive[repeat], ones)
    )


def test_auc_by_counting_pairs():
    score, positive = np.array([0.9, 0.5, 0.5, 0.1]), np.array([True, True, False, False])
    assert run.auc(score, positive, np.ones(4)) == 3.5 / 4
    assert math.isnan(run.auc(score, np.ones(4, bool), np.ones(4)))


ANSWERS = [
    ("A stack removes the newest item first.", 2),
    ("The newest item is removed first from a stack.", 2),
    ("A stack removes items.", 1),
    ("It is a kind of tree with leaves.", 0),
    ("A stack never removes the newest item first.", 0),
    ("newest item", 1),
    ("", 0),
]


def _items(part, exercise):
    return [
        {
            "id": f"{exercise}.Q0{q}.A0{n}",
            "part": part,
            "question": f"{exercise}.Q0{q}",
            "reference": f"A stack removes the newest item first, rule {q}.",
            "answer": answer,
            "value": value,
            "mark": 2.0 * value,
            "marker1": 2.0 * value,
            "marker2": 2.5 * value,
        }
        for q in (1, 2, 3)
        for n, (answer, value) in enumerate(ANSWERS)
    ]


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "DRAWS", 50)
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "mohler_dev.json").write_text(json.dumps(_items("dev", "E01")), encoding="utf-8")
    (folder / "mohler_test.json").write_text(json.dumps(_items("test", "E02")), encoding="utf-8")
    return folder


def test_input_checks_and_negation_are_recorded_but_do_not_change_the_main_view(data):
    items = _items("dev", "E01")[: len(ANSWERS)]
    encoders, _ = run.build_encoders(data, "mohler", BagOfWordsEncoder())
    rows = run.score_items(items, encoders)
    assert rows[4].negation["minilm"]
    assert rows[5].refused and rows[5].score["minilm"] is not None  # words without a verb
    assert rows[6].score["minilm"] is None  # a blank answer has no score
    plain, checked = run.answers(rows), run.answers(rows, checks=True)
    assert plain[5].concepts["minilm"][0].score is not None
    assert checked[5].concepts["minilm"][0].score is None
    assert not run.answers(rows, guard=False)[4].concepts["minilm"][0].negation


def test_tfidf_never_sees_a_test_answer(data):
    encoder = BagOfWordsEncoder()
    _, before = run.build_encoders(data, "mohler", encoder)
    items = _items("test", "E02")
    for item in items:
        item["answer"] = "zebra quokka"
    (data / "mohler_test.json").write_text(json.dumps(items), encoding="utf-8")
    assert run.build_encoders(data, "mohler", encoder)[1] == before


def test_dev_then_test_once(data, tmp_path):
    out, encoder = tmp_path / "out", BagOfWordsEncoder()
    dev = run.run_dev(data, "mohler", out, encoder)
    lock = out / "lock-mohler.json"
    result = run.run_test(data, "mohler", lock, out, encoder)
    assert result["settings"] == dev["settings"]
    main = result["results"]["main"]
    assert main["answers"] == 21 and main["questions"] == 3
    assert main["values"] == {"2": 6, "1": 6, "0": 9}
    assert main["always_detected"]["precision"] == pytest.approx(6 / 21)
    assert main["markers"]["same_value_2_or_not"] == 1.0
    f1 = main["main_grid"]["minilm"]["f1"]
    assert main["intervals"]["minilm_f1"]["value"] == pytest.approx(f1, abs=1e-4)
    assert set(main) >= {"equal_grid", "best_f1", "input_checks_on", "negation_guard_off"}
    text = (out / "scores-test-mohler.csv").read_text(encoding="utf-8")
    assert "stack" not in text
    with pytest.raises(SystemExit, match="first test result is kept"):
        run.run_test(data, "mohler", lock, out, encoder)
    with pytest.raises(SystemExit, match="nothing is overwritten"):
        run.run_dev(data, "mohler", out, encoder)


def test_test_run_refuses_changed_data_scripts_or_dataset(data, tmp_path, monkeypatch):
    out, encoder = tmp_path / "out", BagOfWordsEncoder()
    run.run_dev(data, "mohler", out, encoder)
    lock, fresh = out / "lock-mohler.json", tmp_path / "fresh"
    with pytest.raises(SystemExit, match="another dataset"):
        run.run_test(data, "scientsbank", lock, fresh, encoder)
    with monkeypatch.context() as patch:
        patch.setattr(run, "scripts_digest", lambda: "changed")
        with pytest.raises(SystemExit, match="script changed"):
            run.run_test(data, "mohler", lock, fresh, encoder)
    path = data / "mohler_test.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(SystemExit, match="test data changed"):
        run.run_test(data, "mohler", lock, fresh, encoder)
    assert not fresh.exists()
