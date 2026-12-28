"""A1.21: the NFR measurement tool's own pieces (percentiles, log scan, synthetic data, guards).

The timed run itself needs a live API and worker, so it is a script, not a test.
"""

import json
import random
from pathlib import Path

import pytest

from scripts.nfr_checks import fixtures, logscan, run, stats

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"


def test_percentile_is_nearest_rank_so_every_value_was_measured():
    values = [float(n) for n in range(1, 21)]  # 1..20
    assert stats.percentile(values, 50) == 10.0
    assert stats.percentile(values, 95) == 19.0
    assert stats.percentile(values, 100) == 20.0
    assert stats.percentile([3.0], 95) == 3.0
    assert stats.percentile([5.0, 1.0, 3.0], 50) == 3.0
    for bad in (0, 101):
        with pytest.raises(ValueError):
            stats.percentile(values, bad)
    with pytest.raises(ValueError):
        stats.percentile([], 50)


def test_summary():
    assert stats.summary([]) == {"n": 0}
    summary = stats.summary([0.1, 0.2, 0.3, 0.4])
    assert summary["n"] == 4 and summary["p50"] == 0.2 and summary["p95"] == 0.4
    assert summary["mean"] == 0.25 and summary["min"] == 0.1 and summary["max"] == 0.4


def test_log_scan_finds_plain_and_url_encoded_values_and_never_returns_them():
    secret = "s3cr3t/value+x"
    logs = {
        "api.log": 'INFO GET /x?token=s3cr3t%2Fvalue%2Bx HTTP/1.1" 200\nclean line',
        "worker.log": "the password was s3cr3t/value+x\nnothing",
        "other.log": "q=s3cr3t%2Fvalue%2Bx",
    }
    findings = logscan.scan(logs, {secret: "password", "absent-value": "email"})
    assert [(f.source, f.label, f.line) for f in findings] == [
        ("api.log", "password", 1),
        ("worker.log", "password", 1),
        ("other.log", "password", 1),
    ]
    assert all(secret not in repr(f) for f in findings)
    assert logscan.scan({"a.log": "fine"}, {"absent-value": "email"}) == []


def test_log_scan_refuses_short_values():
    with pytest.raises(ValueError):
        logscan.scan({"a.log": "x"}, {"short": "password"})


def test_synthetic_fixtures_add_labelled_notes_and_thirty_mcqs(tmp_path):
    target = tmp_path / "fx"
    added = fixtures.build(FIXTURES, target, notes=12)
    assert added == {"notes": 12, "mcqs": 30, "descriptive_word_limit": 600}
    resources = json.loads((target / "resources.json").read_text())["resources"]
    load = [r for r in resources if r["key"].startswith("LOAD-NOTE-")]
    assert len(load) == 12 and all(r["title"].startswith(fixtures.LOAD_LABEL) for r in load)
    assert all(r["body_markdown"].count(" ") > 100 for r in load)
    mcqs = json.loads((target / "questions_mcq.json").read_text())["questions"]
    gsa = [q for q in mcqs if q["key"].startswith("LOAD-MCQ-")]
    assert len(gsa) == 30 and {q["subject"] for q in gsa} == {"GSA"}
    assert all(q["correct"] in {o["id"] for o in q["options"]} for q in gsa)
    written = json.loads((target / "questions_descriptive.json").read_text())["questions"]
    assert {q["word_limit"] for q in written} == {600}
    original = json.loads((FIXTURES / "questions_descriptive.json").read_text())["questions"]
    assert {q["word_limit"] for q in original} == {400}  # the repo's fixtures are untouched
    # The source files are untouched, and the build is repeatable.
    original = json.loads((FIXTURES / "resources.json").read_text())["resources"]
    assert not any(r["key"].startswith("LOAD-") for r in original)
    again = tmp_path / "again"
    fixtures.build(FIXTURES, again, notes=12)
    assert (again / "resources.json").read_text() == (target / "resources.json").read_text()


def test_synthetic_fixtures_seed_as_placeholder_content(tmp_path):
    from scripts.seed_build import build

    target = tmp_path / "fx"
    fixtures.build(FIXTURES, target, notes=5)
    data = build(target, None, publish=True)
    assert set(data.sets) == {"placeholder"}


def test_writing_answer_length_and_marker():
    rng = random.Random(1)
    text = fixtures.writing_answer(rng, 300, "ANSabc12345", "First point. Second point.")
    assert len(text.split()) == 300 and text.startswith("Synthetic answer ANSabc12345.")
    assert len(fixtures.writing_answer(rng, 900, "ANSabc12345", "").split()) == 590


def test_writing_answers_pass_the_input_checks_so_the_model_path_is_timed():
    """Run 3 used verbless filler: every answer was "unsupported input" (guidance only), so the
    model was never called and the compute times meant nothing. The answers must be prose."""
    from app.ai.text_windows import analyse
    from app.schemas.rubrics import Concept
    from app.services.answer_checks import CheckLimits, check
    from scripts.seed_build import concept_resource_ids

    rubric = json.loads((FIXTURES / "rubrics.json").read_text())["rubrics"][0]
    concepts = [Concept.model_validate(concept_resource_ids(c)) for c in rubric["concepts"]]
    for seed in range(8):
        rng = random.Random(seed)
        size = rng.randint(150, 590)
        text = fixtures.writing_answer(rng, size, "ANSabc12345", rubric["model_answer"])
        blocking, _ = check(text, analyse(text), concepts, CheckLimits())
        assert blocking == [], (seed, [f.code for f in blocking])


@pytest.mark.parametrize(
    ("uri", "message"),
    [
        ("mongodb://localhost:27017/css_compass", "_scratch"),
        ("mongodb://db.example.test:27017/x_scratch", "this machine"),
    ],
)
def test_run_refuses_unsafe_targets(tmp_path, uri, message):
    with pytest.raises(run.RunRefusedError, match=message):
        run.check_target(uri, tmp_path / "out")


def test_run_refuses_an_existing_folder(tmp_path):
    with pytest.raises(run.RunRefusedError, match="already exists"):
        run.check_target("mongodb://localhost:27017/x_scratch", tmp_path)


def test_run_refuses_a_database_that_is_not_empty(tmp_path, db):
    from app.db import get_client

    name = "css_compass_nfrcheck_scratch"
    client = get_client()
    client[name]["x"].insert_one({"a": 1})
    try:
        with pytest.raises(run.RunRefusedError, match="not empty"):
            from app.config import get_settings
            from urllib.parse import urlsplit
            uri = urlsplit(get_settings().mongodb_uri)._replace(path="/" + name)
            run.check_target(uri.geturl(), tmp_path / "out")
    finally:
        client.drop_database(name)
