"""The M07 label-agreement tool, on invented items. Nothing here is a result."""

import csv
import hashlib
import json

import pytest

from scripts.m07_compare import run

HEADER = ["item_id", "title", "excerpt", "split", "ai_relevant", "ai_category"]
ROWS = [
    # suggested by the app: satellite 2 + internet 1 = 3 of 6
    ["S-1", "Satellite internet", "A test launch.", "DEV", "1", "SCIENCE_TECH"],
    # held, one word matched
    ["S-2", "Court date", "A hearing is set.", "DEV", "1", "GOVERNANCE"],
    # held, no word matched
    ["S-3", "Village fair", "Stalls open.", "DEV", "0", ""],
    # the app suggests a category, the label says not relevant
    ["S-4", "Inflation and the rupee", "Prices move.", "DEV", "0", ""],
]


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([HEADER, *rows])
    return path


@pytest.fixture
def labels(tmp_path):
    return _write(tmp_path / "labels.csv", ROWS)


def test_counts_a_held_item_as_no_suggestion(labels):
    summary = run.summarise(run.sort_items(run.load(labels)), "synthetic")
    assert summary["flags"] == {"SUGGESTED": 2, "WEAK": 2}
    main = summary["main_view"]
    assert main["relevance"] == {
        "items": 4,
        "both_relevant": 1,
        "both_not": 1,
        "label_only": 1,
        "app_only": 1,
        "agreement": 0.5,
        "kappa": 0.0,
    }
    assert main["category"]["app_named_a_category"] == 1
    assert main["category"]["table"]["GOVERNANCE"][run.HELD] == 1
    assert main["category"]["per_category"]["SCIENCE_TECH"] == {"labelled": 1, "same": 1}


def test_loose_view_uses_any_matched_word(labels):
    loose = run.summarise(run.sort_items(run.load(labels)), "synthetic")["loose_view"]
    assert loose["relevance"]["both_relevant"] == 2
    assert loose["category"]["same_category"] == 2


def test_leading_category_is_none_for_a_tie_or_no_match():
    assert run.leading_category("Pakistan and India") is None
    assert run.leading_category("A village fair") is None
    assert run.leading_category("Smog over Lahore") == "ENVIRONMENT"


def test_kappa_is_undefined_when_both_sides_never_vary():
    assert run.binary([(True, True), (True, True)])["kappa"] is None


@pytest.mark.parametrize(
    "row",
    [
        ["S-9", "a", "b", "TEST", "1", "ECONOMY"],
        ["S-9", "a", "b", "DEV", "yes", "ECONOMY"],
        ["S-9", "a", "b", "DEV", "1", ""],
        ["S-9", "a", "b", "DEV", "1", "SPORT"],
        ["S-9", "a", "b", "DEV", "0", "ECONOMY"],
        ["S-1", "a", "b", "DEV", "0", ""],
    ],
)
def test_refuses_test_rows_and_bad_labels(tmp_path, row):
    path = _write(tmp_path / "bad.csv", [ROWS[0], row])
    with pytest.raises(run.DataError):
        run.load(path)


def test_refuses_a_file_that_changed_after_it_was_locked(labels, tmp_path):
    digest = hashlib.sha256(labels.read_bytes()).hexdigest()
    assert len(run.load(labels, digest)) == 4
    labels.write_bytes(labels.read_bytes() + b"\n")
    out = tmp_path / "out"
    argv = ["--labels", str(labels), "--sha256", digest, "--labeller", "ai", "--out", str(out)]
    assert run.main(argv) == 2
    assert not out.exists()


def test_summary_files_carry_the_warning_and_no_titles(labels, tmp_path):
    out = tmp_path / "out"
    argv = ["--labels", str(labels), "--labeller", "ai", "--out", str(out)]
    assert run.main(argv) == 0
    text = (out / "summary.md").read_text(encoding="utf-8")
    assert "NOT ACCURACY" in text
    for name in ("summary.md", "summary.json"):
        assert "Satellite internet" not in (out / name).read_text(encoding="utf-8")
    assert json.loads((out / "summary.json").read_text(encoding="utf-8"))["items"] == 4
    assert run.main(argv) == 2  # never overwrites
