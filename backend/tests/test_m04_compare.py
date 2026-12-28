"""D50: the M04 recency check (X1 against the app's rule M04-R1) on synthetic students.

These tests check the tool and its rule, not which method is better. Nothing here is a result.
"""

import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from app.services import evidence
from scripts.m04_compare import methods, run, simulate
from scripts.m04_compare.methods import Setting


@pytest.fixture(scope="module")
def world() -> simulate.World:
    return simulate.make_world(5)


def test_weighted_score_matches_the_formula() -> None:
    # Newest first: weights 1, 0.5, 0.25 with h = 1.
    s = methods.weighted_score([1.0, 0.0, 1.0], half_life=1)
    assert s == pytest.approx((1 + 1 + 0 + 0.25) / (2 + 1.75))
    assert methods.weighted_score([], half_life=2) is None


def test_a_very_long_half_life_with_window_five_is_the_app_rule(world: simulate.World) -> None:
    """With w close to 1 on every question X1 reduces to M04-R1: same indicators, same list."""
    near_flat = Setting(half_life=math.inf, window=5)  # every weight is exactly 1
    for scenario in simulate.SCENARIOS:
        for student in simulate.make_students(world, scenario, 40, seed=9):
            base = methods.baseline_indicators(student.items)
            cand = methods.recency_indicators(student.items, near_flat)
            assert base.keys() == cand.keys()
            for topic in base:
                (b,), (c,) = base[topic], cand[topic]
                assert (b.n, b.label, b.kept) == (c.n, c.label, c.kept)
                assert c.s == b.s
            assert run.baseline(student, world) == run.candidate(student, world, near_flat)


def test_recency_keeps_one_result_per_question(world: simulate.World) -> None:
    """A retry replaces the earlier mark in X1 as in M04-R1, and n counts distinct questions."""
    student = simulate.make_students(world, "stable", 1, seed=3)[0]
    first = student.items[0]
    retry = replace(first, x=1 - first.x, submitted_at=student.items[-1].submitted_at)
    items = (*student.items, replace(retry, submitted_at=retry.submitted_at.replace(year=2027)))
    topic = first.topic_ids[0]
    (indicator,) = methods.recency_indicators(items, Setting(2, None))[topic]
    assert len({i.question_id for i in indicator.kept}) == indicator.n
    assert indicator.kept[0].question_id == first.question_id
    assert indicator.kept[0].x == 1 - first.x
    assert indicator.label == evidence.classify(indicator.s, indicator.n)


def test_the_simulator_is_repeatable_and_plants_the_weakest_topic(world: simulate.World) -> None:
    again = simulate.make_world(5)
    assert again == world
    for scenario in simulate.SCENARIOS:
        one = simulate.make_students(world, scenario, 30, seed=4)
        two = simulate.make_students(again, scenario, 30, seed=4)
        assert one == two
        for student in one:
            assert simulate.HISTORY_MIN <= student.length <= simulate.HISTORY_MAX
            ends = sorted(student.theta_end)
            assert ends[1] - ends[0] >= 0.6 - 1e-9  # the planted margin
            changed = [
                t
                for t in range(simulate.N_TOPICS)
                if student.theta_start[t] != student.theta_end[t]
            ]
            if scenario == "stable":
                assert changed == []
            else:
                (moving,) = changed
                fading = scenario == "declining"
                assert (simulate.TOPICS[moving] == student.weakest) is fading


def test_marks_are_whole_and_within_the_maximum(world: simulate.World) -> None:
    for student in simulate.make_students(world, "improving", 20, seed=8):
        for item in student.items:
            assert item.mark == int(item.mark)
            assert 0 <= item.mark <= item.max_mark
            assert item.x == item.mark / item.max_mark


def test_score_reads_the_truth_and_the_list() -> None:
    world = simulate.make_world(5)
    student = simulate.make_students(world, "stable", 1, seed=1)[0]
    weakest = student.weakest
    entry = methods.Ranked("r" * 24, weakest, 0.9, 0.6, 1, 1)
    outcome = run.score(student, methods.Recommendation(weakest, (entry,)))
    assert (outcome.hit, outcome.list_top1, outcome.in_list) == (1, 1, 1)
    assert outcome.weak_share == 1.0 and outcome.strong_share == 0.0
    nothing = run.score(student, methods.Recommendation(None, ()))
    assert (nothing.hit, nothing.weak_share) == (0, None)


def _summary(difference: float, low: float) -> dict:
    return {"measures": {"hit": {"difference": difference}}, "top1_difference_ci95": [low, 1]}


def test_the_decision_rule_needs_all_three_checks() -> None:
    good = {
        "improving": _summary(0.06, 0.01),
        "declining": _summary(0.05, 0.001),
        "stable": _summary(-0.01, -0.03),
    }
    assert run.decide(good)["X1_better"] is True
    for scenario, bad in (
        ("improving", _summary(0.04, 0.01)),
        ("declining", _summary(0.08, 0.0)),
        ("stable", _summary(-0.01, -0.031)),
    ):
        decision = run.decide({**good, scenario: bad})
        assert decision["X1_better"] is False
        assert decision["checks"][scenario]["passed"] is False
        assert "unchanged" in decision["app"]


def test_break_even_share() -> None:
    found = {
        "stable": _summary(-0.02, -0.04),
        "improving": _summary(0.10, 0.05),
        "declining": _summary(0.06, 0.02),
    }
    # pooled(p) = -0.02 p + 0.08 (1 - p) = 0  ->  p = 0.8
    assert run.break_even(found) == pytest.approx(0.8)
    found["stable"] = _summary(0.01, -0.01)
    assert run.break_even(found) is None


def test_bootstrap_is_paired_and_repeatable() -> None:
    a = [0, 1, 0, 1, 0, 1, 0, 1]
    assert run.bootstrap(a, a, seed=1) == (0.0, 0.0)
    b = [1, 1, 1, 1, 0, 1, 0, 1]
    assert run.bootstrap(a, b, seed=1) == run.bootstrap(a, b, seed=1)
    low, high = run.bootstrap(a, b, seed=1)
    assert 0 <= low <= 0.25 <= high <= 1


def test_test_refuses_without_a_frozen_setting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(run, "FROZEN", None)
    assert run.main(["test", "--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()


def test_tune_and_test_write_their_files(tmp_path: Path, monkeypatch) -> None:
    small = {"world_seed": 3, "count": 12, "seeds": {"stable": 1, "improving": 2, "declining": 3}}
    monkeypatch.setattr(run, "DEV", small)
    monkeypatch.setattr(run, "TEST", small)
    monkeypatch.setattr(run, "BOOTSTRAP_RESAMPLES", 50)
    assert run.main(["tune", "--out", str(tmp_path / "dev")]) == 0
    tuning = json.loads((tmp_path / "dev" / "dev_tuning.json").read_text(encoding="utf-8"))
    assert "SYNTHETIC" in tuning["notice"]
    assert len(tuning["grid"]) == len(methods.GRID)
    assert tuning["chosen"] in {s.name for s in methods.GRID}
    monkeypatch.setattr(run, "FROZEN", Setting(3, 5))
    assert run.main(["test", "--out", str(tmp_path / "test")]) == 0
    manifest = json.loads((tmp_path / "test" / "test_manifest.json").read_text(encoding="utf-8"))
    assert manifest["X1_setting"] == "h=3,window=5"
    assert set(manifest["by_scenario"]) == set(simulate.SCENARIOS)
    assert manifest["decision"]["app"].startswith("unchanged")
    rows = (tmp_path / "test" / "test_next_actions.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 + 3 * 12
    assert run.main(["tune", "--out", str(tmp_path / "dev")]) == 2  # never overwrites
