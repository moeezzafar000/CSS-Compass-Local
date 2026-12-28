"""D42: the one-off held-out check of the assistant's refusal limit, on the synthetic fixture.

The model-free BagOfWordsEncoder stands in for MiniLM, so these tests check the command and
its adoption rule, not retrieval quality. Nothing here is a result.
"""

import csv
import hashlib
import json
from pathlib import Path

import pytest

from app.db import get_client
from scripts.m08_compare import heldout
from scripts.m08_compare.data import DataError, load_notes, load_queries
from tests.m08_samples import BagOfWordsEncoder
from tests.test_m08_compare import NOTES, QUERIES, scratch  # noqa: F401 (fixture)


def _heldout_file(tmp_path: Path, split: str = "TEST") -> Path:
    with QUERIES.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["split"] = split
    path = tmp_path / "heldout_queries.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _argv(queries: Path, out: Path, sha: str, candidate: str = "0.30") -> list[str]:
    return [
        "--notes",
        str(NOTES),
        "--queries",
        str(queries),
        "--sha256",
        sha,
        "--candidate",
        candidate,
        "--out",
        str(out),
    ]


def _row(t: float, recall: float, rejection: float, false_refusal: float) -> dict:
    return {
        "threshold": t,
        "recall5": recall,
        "rejection": rejection,
        "false_refusal": false_refusal,
    }


def test_the_candidate_is_adopted_only_when_it_clearly_beats_the_current_threshold() -> None:
    current = _row(0.45, 0.90, 0.60, 0.05)  # balanced 0.75
    assert heldout.verdict(current, _row(0.55, 0.85, 0.80, 0.10))["adopt"]  # 0.825, +0.075
    assert not heldout.verdict(current, _row(0.50, 0.88, 0.68, 0.08))["adopt"]  # +0.03 only
    assert not heldout.verdict(current, _row(0.60, 0.70, 1.00, 0.30))["adopt"]  # refuses 30%
    assert not heldout.verdict(current, dict(current))["adopt"]  # the same threshold


def test_only_test_rows_are_read(tmp_path) -> None:
    notes = load_notes(NOTES)
    with pytest.raises(DataError, match="only TEST"):
        load_queries(_heldout_file(tmp_path, "DEV"), notes, split="TEST")


def test_a_changed_heldout_file_is_refused(tmp_path, capsys) -> None:
    path = _heldout_file(tmp_path)
    out = tmp_path / "run"
    assert heldout.main(_argv(path, out, "0" * 64), encoder=BagOfWordsEncoder()) == 2
    assert "locked hash" in capsys.readouterr().err
    assert not out.exists()


def test_the_check_scores_two_thresholds_only_and_drops_the_scratch_database(
    scratch,  # noqa: F811
    tmp_path,
    capsys,
) -> None:
    path = _heldout_file(tmp_path)
    out = tmp_path / "run"
    assert heldout.main(_argv(path, out, _sha(path)), encoder=BagOfWordsEncoder()) == 0
    assert scratch not in get_client().list_database_names()
    with (out / "detail.csv").open(encoding="utf-8", newline="") as handle:
        detail = list(csv.DictReader(handle))
    assert {row["threshold"] for row in detail} == {"0.3", "0.45"}
    assert len(detail) == 2 * 11  # two thresholds, 11 synthetic queries, topic scope only
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["split"] == "TEST" and manifest["scope"] == "topic"
    assert manifest["notice"].startswith("HELD-OUT CHECK, RUN ONCE")
    assert manifest["inputs"]["queries"]["sha256"] == _sha(path)
    assert set(manifest["paired"]) == {
        "only_current_right",
        "only_candidate_right",
        "both_right",
        "both_wrong",
    }
    assert sum(manifest["paired"].values()) == 11
    assert "Verdict:" in capsys.readouterr().out
    # Never overwritten.
    assert heldout.main(_argv(path, out, _sha(path)), encoder=BagOfWordsEncoder()) == 2
