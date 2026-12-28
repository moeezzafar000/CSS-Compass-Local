"""A1.16: the M08 retrieval comparison tool (E5, DEV only), on the synthetic fixture.

The model-free BagOfWordsEncoder stands in for MiniLM, so these tests check the tool, not
retrieval quality. Nothing here is a result.
"""

import csv
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

from app.config import get_settings
from app.db import get_client, get_db
from app.repositories import resource_chunks
from app.services import retrieval
from scripts.m08_compare import bm25, metrics, run
from scripts.m08_compare.data import DataError, Query, load_notes, load_queries
from tests.m08_samples import BagOfWordsEncoder

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"
NOTES = FIXTURES / "m08_retrieval_synthetic_notes.json"
QUERIES = FIXTURES / "m08_retrieval_synthetic_queries.csv"


@pytest.fixture
def notes():
    return load_notes(NOTES)


@pytest.fixture
def queries(notes):
    return load_queries(QUERIES, notes)


def _write_queries(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def _rows() -> list[dict[str, str]]:
    with QUERIES.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# BM25 -------------------------------------------------------------------------------------


def test_bm25_matches_the_kit_formula_by_hand() -> None:
    units = ["river dam water", "water", "budget tax"]
    # "dam": df 1 of 3; tf 1; doc length 3, average 2.
    idf = math.log(1 + (3 - 1 + 0.5) / (1 + 0.5))
    expected = idf * 1 * 2.5 / (1 + 1.5 * (0.25 + 0.75 * 3 / 2))
    assert bm25.scores("dam", units)[0] == pytest.approx(expected)
    assert bm25.scores("dam", units)[1:] == [0.0, 0.0]


def test_bm25_returns_no_unit_without_a_shared_word_and_breaks_ties_by_key() -> None:
    units = {"B": ["water board"], "A": ["water board"], "C": ["season ticket"]}
    ranked = bm25.rank("Water?", units)
    assert [k for k, _ in ranked] == ["A", "B"]
    assert bm25.rank("nothing shared", units) == []


def test_bm25_scores_a_note_by_its_best_chunk() -> None:
    units = {"N1": ["timetable dash station", "season ticket"], "N2": ["dash"]}
    ranked = dict(bm25.rank("timetable dash", units))
    one_chunk = bm25.scores("timetable dash", ["timetable dash station", "season ticket", "dash"])
    assert ranked["N1"] == pytest.approx(one_chunk[0])


# Inputs -----------------------------------------------------------------------------------


def test_fixture_loads_with_answerable_and_unsupported_queries(notes, queries) -> None:
    assert len(notes) == 8
    assert sum(q.answerable for q in queries) == 8
    assert sum(not q.answerable for q in queries) == 3


def test_only_dev_queries_are_scored(tmp_path, notes) -> None:
    rows = _rows()
    rows[0]["split"] = "TEST"
    with pytest.raises(DataError, match="only DEV"):
        load_queries(_write_queries(tmp_path / "q.csv", rows), notes)


@pytest.mark.parametrize("folder", ["TEST", "private-do-not-open"])
def test_test_and_private_folders_are_never_read(tmp_path, folder) -> None:
    inside = tmp_path / folder
    inside.mkdir()
    (inside / "notes.json").write_text(NOTES.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(DataError, match="not read"):
        load_notes(inside / "notes.json")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"answerable": "0"}, "answerable flag"),
        ({"relevant_resource_keys": "SYN-NOTE-B1-1"}, "not in its topic"),
        ({"relevant_resource_keys": "SYN-NOTE-A1-1;SYN-NOTE-A1-1"}, "duplicate relevant"),
        ({"query": "x" * 1001}, "1000 characters"),
        ({"topic": "SYN-A-09"}, "no note"),
    ],
)
def test_bad_query_rows_are_refused(tmp_path, notes, change, message) -> None:
    rows = _rows()
    rows[0].update(change)
    with pytest.raises(DataError, match=message):
        load_queries(_write_queries(tmp_path / "q.csv", rows), notes)


def test_duplicate_query_ids_are_refused(tmp_path, notes) -> None:
    rows = _rows()
    rows[1]["query_id"] = rows[0]["query_id"]
    with pytest.raises(DataError, match="duplicate query"):
        load_queries(_write_queries(tmp_path / "q.csv", rows), notes)


def test_video_and_duplicate_notes_are_refused(tmp_path) -> None:
    data = json.loads(NOTES.read_text(encoding="utf-8"))
    data["resources"][0]["type"] = "VIDEO"
    (tmp_path / "v.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DataError, match="VIDEO"):
        load_notes(tmp_path / "v.json")
    data = json.loads(NOTES.read_text(encoding="utf-8"))
    data["resources"].append(data["resources"][0])
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DataError, match="duplicate resource"):
        load_notes(tmp_path / "d.json")


# Measures ---------------------------------------------------------------------------------

ANSWERABLE = Query("Q1", "F", "S", "T", "q", ("A", "B"))
UNSUPPORTED = Query("Q2", "F", "S", "T", "q", ())


def test_recall_and_reciprocal_rank_follow_the_srs_definition() -> None:
    o = metrics.outcome(ANSWERABLE, ["C", "B"], [0.9, 0.8], {"A", "B", "C"})
    assert (o.recall5, o.rr5, o.correct_rejection, o.refused) == (0.5, 0.5, None, False)
    refused = metrics.outcome(ANSWERABLE, [], [], {"A", "B", "C"})
    assert (refused.recall5, refused.rr5, refused.refused) == (0.0, 0.0, True)


def test_an_unsupported_query_counts_only_when_nothing_is_returned() -> None:
    assert metrics.outcome(UNSUPPORTED, [], [], {"A"}).correct_rejection == 1
    assert metrics.outcome(UNSUPPORTED, ["A"], [0.2], {"A"}).correct_rejection == 0


@pytest.mark.parametrize(
    "returned", [["A", "A"], ["A", "B", "C", "D", "E", "F"], ["Z"]], ids=["dup", "six", "out"]
)
def test_an_invalid_result_stops_the_run(returned) -> None:
    pool = {"A", "B", "C", "D", "E", "F"}
    with pytest.raises(ValueError):
        metrics.outcome(ANSWERABLE, returned, [0.5] * len(returned), pool)


def test_summary_keeps_its_denominators() -> None:
    rows = [
        metrics.outcome(ANSWERABLE, ["A"], [0.9], {"A", "B"}),
        metrics.outcome(ANSWERABLE, [], [], {"A", "B"}),
        metrics.outcome(UNSUPPORTED, [], [], {"A", "B"}),
    ]
    assert metrics.summary(rows) == {
        "recall5": 0.25,
        "mrr5": 0.5,
        "rejection": 1.0,
        "false_refusal": 0.5,
        "n_answerable": 2,
        "n_unsupported": 1,
        "max_pool": 2,
    }


def test_suggestion_prefers_balance_then_mrr_then_the_current_threshold() -> None:
    def row(t, recall, rejection, mrr):
        return {"threshold": t, "recall5": recall, "rejection": rejection, "mrr5": mrr}

    rows = [row(0.3, 1.0, 0.0, 0.9), row(0.4, 0.8, 0.6, 0.7), row(0.5, 0.8, 0.6, 0.7)]
    assert metrics.suggest(rows, 0.45)["threshold"] in {0.4, 0.5}
    assert metrics.suggest(rows + [row(0.6, 0.6, 0.8, 0.8)], 0.45)["threshold"] == 0.6
    assert metrics.suggest(rows, None)["threshold"] == 0.4  # BM25: lowest on a tie
    assert metrics.suggest([row(0.1, None, None, None)], 0.45) is None


# The comparison ---------------------------------------------------------------------------


@pytest.fixture
def chunks_db(db):
    db.drop_collection("resource_chunks")
    resource_chunks.ensure_indexes.cache_clear()
    return db


def test_compare_runs_the_apps_own_search_at_every_threshold(chunks_db, notes, queries) -> None:
    encoder = BagOfWordsEncoder()
    result = run.compare(notes, queries, encoder)
    grid = {"minilm": run.MINILM_GRID, "bm25-note": run.BM25_GRID, "bm25-chunk": run.BM25_GRID}
    assert len(result.summary) == sum(len(g) for g in grid.values()) * len(run.SCOPES)
    assert len(result.detail) == len(result.summary) * len(queries)
    assert result.info["largest_pool"] == {"topic": 3, "subject": 5, "all": 8}
    # The minilm rows are exactly what the assistant's search returns.
    q = queries[0]
    direct = retrieval.search(
        q.text, topic_id=run.code_id("topic", q.topic), threshold=0.45, encoder=encoder
    )
    keys = {str(run.code_id("note", n.key)): n.key for n in notes}
    row = next(
        r
        for r in result.detail
        if (r["system"], r["scope"], r["threshold"], r["query_id"])
        == ("minilm", "topic", 0.45, q.query_id)
    )
    assert row["returned_keys"] == ";".join(keys[h.resource_id] for h in direct.hits)


def test_wider_scopes_only_add_distractors(chunks_db, notes, queries) -> None:
    result = run.compare(notes, queries, BagOfWordsEncoder())
    for r in result.detail:
        assert r["pool_size"] >= 1
        assert len([k for k in r["returned_keys"].split(";") if k]) <= 5
    at_zero = [
        r for r in result.summary if r["threshold"] == 0.0 and r["system"].startswith("bm25")
    ]
    assert all(r["n_answerable"] == 8 and r["n_unsupported"] == 3 for r in at_zero)


def test_a_note_without_chunks_stops_the_run(chunks_db, notes, queries, monkeypatch) -> None:
    chunks_db.drop_collection("resource_chunks")
    monkeypatch.setattr(retrieval, "sync", lambda encoder: retrieval.SyncReport())
    with pytest.raises(DataError, match="without searchable chunks"):
        run.compare(notes, queries, BagOfWordsEncoder())


# The command ------------------------------------------------------------------------------


@pytest.fixture
def scratch(monkeypatch):
    """Point the app at a new `_scratch` database for one test, then put everything back."""
    name = f"{get_db().name}_m08_scratch"
    uri = urlunsplit(urlsplit(os.environ["MONGODB_URI"])._replace(path=f"/{name}"))
    get_client().drop_database(name)
    monkeypatch.setenv("MONGODB_URI", uri)
    get_settings.cache_clear()
    get_client.cache_clear()
    resource_chunks.ensure_indexes.cache_clear()
    yield name
    get_client().drop_database(name)
    monkeypatch.undo()
    get_settings.cache_clear()
    get_client.cache_clear()
    resource_chunks.ensure_indexes.cache_clear()


def _argv(out: Path, kind: str = "synthetic") -> list[str]:
    return [
        "--notes",
        str(NOTES),
        "--queries",
        str(QUERIES),
        "--data-kind",
        kind,
        "--out",
        str(out),
    ]


def test_command_writes_a_labelled_report_and_drops_the_scratch_database(
    scratch, tmp_path, capsys
) -> None:
    out = tmp_path / "run"
    assert run.main(_argv(out), encoder=BagOfWordsEncoder()) == 0
    assert scratch not in get_client().list_database_names()
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["notice"].startswith("SYNTHETIC DEVELOPMENT OUTPUT")
    assert manifest["split"] == "DEV"
    assert manifest["app"]["threshold_in_use"] == 0.45
    assert {s["system"] for s in manifest["suggestions"]} == set(run.SYSTEMS)
    assert len(manifest["inputs"]["notes"]["sha256"]) == 64
    text = (out / "detail.csv").read_text(encoding="utf-8")
    assert "reservoir" not in text  # ids and numbers only, no note or query text
    assert "SYNTHETIC DEVELOPMENT OUTPUT" in capsys.readouterr().out
    assert run.main(_argv(out), encoder=BagOfWordsEncoder()) == 2  # never overwritten


def test_command_refuses_a_database_that_is_not_scratch(tmp_path, db, capsys) -> None:
    assert run.main(_argv(tmp_path / "run"), encoder=BagOfWordsEncoder()) == 2
    assert "_scratch" in capsys.readouterr().err
    assert not (tmp_path / "run").exists()


def test_command_refuses_a_scratch_database_that_holds_data(scratch, tmp_path, capsys) -> None:
    get_db()["anything"].insert_one({"x": 1})
    assert run.main(_argv(tmp_path / "run"), encoder=BagOfWordsEncoder()) == 2
    assert "not empty" in capsys.readouterr().err
    assert get_db()["anything"].count_documents({}) == 1  # left alone


def test_draft_data_is_labelled_as_unreviewed(scratch, tmp_path) -> None:
    out = tmp_path / "run"
    assert run.main(_argv(out, "draft"), encoder=BagOfWordsEncoder()) == 0
    notice = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["notice"]
    assert "no person has reviewed" in notice
