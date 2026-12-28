"""The fact-checker test tools (docs/experiments/M05-fact-check.md), without the real models."""

import json

import numpy as np
import pytest

from scripts.m05_factcheck import run
from scripts.m05_factcheck.run import CONTRADICTORY, CORRECT, Row

PARTIAL = 2


def row(n: int, label: int, contradicts: float, similarity: float = 0.8, detected=None) -> Row:
    shown = similarity >= 0.6 if detected is None else detected
    return Row(str(n), "train", f"q{n % 3}", label, similarity, shown, contradicts, 0.0)


def ones(rows):
    return np.ones(len(rows))


def test_shares_count_only_answers_shown_as_detected():
    rows = [
        row(0, CONTRADICTORY, 0.9),
        row(1, CONTRADICTORY, 0.1),
        row(2, CONTRADICTORY, 0.9, similarity=0.5),  # uncertain today, so not in "caught"
        row(3, CORRECT, 0.9),
        row(4, CORRECT, 0.1),
        row(5, CORRECT, 0.1),
        row(6, PARTIAL, 0.1),
    ]
    m = run.measures(rows, 0.5, ones(rows))
    assert m["caught"] == 1 / 2
    assert m["false_alarms"] == pytest.approx(1 / 3)
    assert m["caught_related"] == pytest.approx(2 / 3)
    assert m["precision_today"] == 3 / 6
    assert m["precision_after"] == 2 / 4
    assert (m["recall_today"], m["recall_after"]) == (1.0, pytest.approx(2 / 3))


def test_unrelated_sentences_are_never_flagged():
    assert run.flags([row(0, CORRECT, 1.0, similarity=0.2)], 0.5).tolist() == [False]


def test_the_quick_test_passes_only_inside_both_limits():
    good = [row(i, CORRECT, 0.0) for i in range(40)]
    bad = [row(100 + i, CONTRADICTORY, 0.97 if i < 4 else 0.0) for i in range(10)]
    assert run.choose(good + bad)[1] == 0.95
    # The same catches with too many false alarms, then too few catches.
    alarms = [row(200 + i, CORRECT, 0.999) for i in range(4)]
    assert run.choose(good + alarms + bad)[1] is None
    assert run.choose(good + bad[3:])[1] is None


def test_the_final_test_needs_a_precision_gain_above_zero():
    def result(caught, alarms, bounds):
        return {
            "measures": {
                "caught": {"value": caught},
                "false_alarms": {"value": alarms},
                "precision_gain": {"bounds": bounds},
            }
        }

    assert run.final_pass(result(0.5, 0.08, [0.01, 0.05]))
    assert not run.final_pass(result(0.5, 0.08, [-0.01, 0.05]))
    assert not run.final_pass(result(0.3, 0.08, [0.01, 0.05]))
    assert not run.final_pass(result(0.5, 0.11, [0.01, 0.05]))


def test_the_checker_reads_the_sentence_the_app_shows():
    class Encoder:
        model_id, max_tokens = "fake", 256

        def count_tokens(self, text):
            return len(text.split())

        def encode(self, texts):
            named = [any(w in t for w in ("Congress", "League")) for t in texts]
            return np.array([[1.0, 0.0] if n else [0.0, 1.0] for n in named])

    class Checker:
        model_id = "fake"

        def check(self, pairs):
            self.pairs = list(pairs)
            return np.array([[0.9, 0.05, 0.05]] * len(self.pairs))

    data = run.items(
        "train",
        [
            {
                "id": "a",
                "question": "Who presented it?",
                "reference_answer": "The League presented it.",
                "student_answer": "It was a big meeting. The Congress presented it.",
                "label": CONTRADICTORY,
            }
        ],
    )
    checker = Checker()
    (found,) = run.score(data, Encoder(), checker)
    assert checker.pairs == [("The Congress presented it.", "The League presented it.")]
    assert found.detected and found.contradicts == 0.9


def test_final_refuses_changed_code_and_an_existing_result(tmp_path):
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"scripts_sha256": "other", "limit": 0.9}))
    args = ["final", "--beetle", str(tmp_path), "--lock", str(lock), "--out", str(tmp_path)]
    with pytest.raises(SystemExit, match="code changed"):
        run.main(args)
    (tmp_path / "final.json").write_text("{}")
    with pytest.raises(SystemExit, match="first result is kept"):
        run.main(args)
