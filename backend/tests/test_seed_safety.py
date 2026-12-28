"""M11 import safety (A1.8): checks before any write, a dry run that matches the real run,
DRAFT by default, no overwriting of approved work, a guarded reset and an undo on failure.

All data is the synthetic placeholder set in data/fixtures, copied to a temp folder and
changed there. Every database is a throwaway one whose name ends in _test.
"""

import csv
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from bson import ObjectId

from app.db import get_client
from scripts import seed
from scripts.seed_build import build
from scripts.seed_checks import FixtureError

REPO = Path(__file__).resolve().parents[2]
CONTENT = ("resources", "rubric_versions", "question_versions")


# ---- helpers ---------------------------------------------------------------


def _copy(tmp_path: Path) -> tuple[Path, Path]:
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    for path in (REPO / "data" / "fixtures").glob("*.json"):
        (fixtures / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    manifest = tmp_path / "sources.csv"
    manifest.write_text(
        (REPO / "data" / "manifests" / "sources.csv").read_text(encoding="utf-8-sig"),
        encoding="utf-8",
    )
    return fixtures, manifest


def _edit(fixtures: Path, name: str, change: Callable[[dict[str, Any]], None]) -> None:
    path = fixtures / name
    body = json.loads(path.read_text(encoding="utf-8"))
    change(body)
    path.write_text(json.dumps(body), encoding="utf-8")


def _problems(fixtures: Path, manifest: Path) -> list[str]:
    with pytest.raises(FixtureError) as caught:
        build(fixtures, manifest)
    return caught.value.problems


def _youtube_links(fixtures: Path) -> None:
    def links(body: dict[str, Any]) -> None:
        for number, lecture in enumerate(body["lectures"]):
            lecture["video_url"] = f"https://www.youtube.com/watch?v=abcdefghi{number:02d}"

    _edit(fixtures, "lectures.json", links)


def _make_real(fixtures: Path, manifest: Path) -> None:
    """Turn the copy into a 'real' set (still synthetic text) with valid lecture links."""
    for path in fixtures.glob("*.json"):
        body = json.loads(path.read_text(encoding="utf-8"))
        if "_meta" in body:
            body["_meta"]["set"] = "real"
            path.write_text(json.dumps(body), encoding="utf-8")
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("[Placeholder] ", ""), encoding="utf-8"
    )
    _youtube_links(fixtures)


@pytest.fixture
def fresh(db) -> Iterator[Any]:
    """An empty throwaway database (every collection gone), dropped again afterwards."""
    assert db.name.endswith("_test")
    get_client().drop_database(db.name)
    yield db
    get_client().drop_database(db.name)


def _snapshot(db: Any) -> dict[str, list[Any]]:
    return {
        name: sorted(db[name].find({}), key=lambda d: str(d["_id"]))
        for name in db.list_collection_names()
        if not name.startswith("system.")
    }


def _statuses(db: Any, collection: str) -> set[str]:
    return {d["status"] for d in db[collection].find({}, {"status": 1})}


# ---- checks that need no database ------------------------------------------


def test_a_repeated_key_is_refused_instead_of_overwritten(tmp_path: Path) -> None:
    """The audit: 58 records were read and 57 stored. Now the repeat is named."""
    fixtures, manifest = _copy(tmp_path)

    def repeat(body: dict[str, Any]) -> None:
        body["questions"].append(dict(body["questions"][0]))

    _edit(fixtures, "questions_mcq.json", repeat)
    problems = _problems(fixtures, manifest)
    assert any("repeats the question key 'MCQ-01'" in p for p in problems)
    assert any("questions_mcq.json MCQ-01" in p for p in problems)


def test_a_key_repeated_in_another_file_or_in_other_case_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def other_file(body: dict[str, Any]) -> None:
        body["questions"][0]["key"] = "mcq-02"  # MCQ-02 is in questions_mcq.json

    _edit(fixtures, "questions_descriptive.json", other_file)
    problems = _problems(fixtures, manifest)
    assert any("repeats the question key 'mcq-02'" in p for p in problems)


def test_a_lecture_cannot_reuse_a_resource_key(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    resource_key = json.loads((fixtures / "resources.json").read_text())["resources"][0]["key"]

    def reuse(body: dict[str, Any]) -> None:
        body["lectures"][0]["key"] = resource_key

    _edit(fixtures, "lectures.json", reuse)
    assert any(
        f"repeats the resource key '{resource_key}'" in p for p in _problems(fixtures, manifest)
    )


def test_repeated_subject_topic_and_source_keys_are_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def repeat_topic(body: dict[str, Any]) -> None:
        body["subjects"][1]["topics"][0]["code"] = body["subjects"][0]["topics"][0]["code"]

    _edit(fixtures, "subjects.json", repeat_topic)
    manifest.write_text(
        manifest.read_text(encoding="utf-8").rstrip("\n")
        + "\nTEAM-PLACEHOLDER,Someone,[Placeholder] again,,2026-12-06,Placeholder,TEAM_AUTHORED\n",
        encoding="utf-8",
    )
    problems = _problems(fixtures, manifest)
    assert any("repeats the topic key" in p for p in problems)
    assert any("repeats the source key 'TEAM-PLACEHOLDER'" in p for p in problems)


def test_a_field_written_twice_in_one_object_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    path = fixtures / "questions_mcq.json"
    text = path.read_text(encoding="utf-8").replace('"max_mark"', '"max_mark": 9, "max_mark"', 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(FixtureError, match="appears twice"):
        build(fixtures, manifest)


def test_a_topic_from_another_subject_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    subjects = json.loads((fixtures / "subjects.json").read_text())["subjects"]
    foreign = next(s["topics"][0]["code"] for s in subjects if s["code"] != "PA")

    def wrong_topic(body: dict[str, Any]) -> None:
        pa = next(q for q in body["questions"] if q["subject"] == "PA")
        pa["topics"] = [foreign]

    _edit(fixtures, "questions_mcq.json", wrong_topic)
    problems = _problems(fixtures, manifest)
    assert any(f"topic '{foreign}' belongs to subject" in p and "not 'PA'" in p for p in problems)


def test_the_same_topic_twice_on_one_item_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def twice(body: dict[str, Any]) -> None:
        topic = body["questions"][0]["topics"][0]
        body["questions"][0]["topics"] = [topic, topic]

    _edit(fixtures, "questions_mcq.json", twice)
    assert any("lists the same topic twice" in p for p in _problems(fixtures, manifest))


def test_source_rows_are_checked(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    with manifest.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    rows[1][6] = "MAGAZINE"  # source_kind
    rows[2][5] = ""  # permission_basis
    rows[3][4] = "06/12/2026"  # access_date
    rows[4][3] = "ftp://example.test/x"  # url
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)
    problems = "\n".join(_problems(fixtures, manifest))
    assert "source_kind 'MAGAZINE' must be one of" in problems
    assert "'permission_basis' is empty" in problems
    assert "access_date '06/12/2026' must look like" in problems
    assert "must start with https://" in problems


def test_a_future_access_date_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    manifest.write_text(manifest.read_text().replace("2026-12-06", "2999-01-01", 1))
    assert any("is in the future" in p for p in _problems(fixtures, manifest))


def test_a_sources_file_with_missing_columns_is_named(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    manifest.write_text("key,publisher,title\nA,B,C\n", encoding="utf-8")
    with pytest.raises(FixtureError, match="missing column.*url.*access_date"):
        build(fixtures, manifest)


def test_lecture_links_must_be_youtube_in_real_content(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    placeholder = build(fixtures, manifest)
    assert sum("not_a_youtube_link" in w for w in placeholder.warnings) == 5  # allowed, but said
    _make_real(fixtures, manifest)
    assert build(fixtures, manifest).sets == {"real"}  # valid links are accepted
    _edit(
        fixtures,
        "lectures.json",
        lambda b: b["lectures"][0].update(video_url="https://example.test/x"),
    )
    _edit(
        fixtures,
        "lectures.json",
        lambda b: b["lectures"][1].update(video_url="https://www.youtube.com/@channel"),
    )
    problems = _problems(fixtures, manifest)
    assert sum("video_url: not_a_youtube_link" in p for p in problems) == 2


def test_resources_follow_the_same_type_rules_as_the_admin_form(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def broken(body: dict[str, Any]) -> None:
        note = next(r for r in body["resources"] if r["type"] == "NOTE")
        del note["body_markdown"]
        paper = next(r for r in body["resources"] if r["type"] == "PAPER")
        del paper["year"]

    _edit(fixtures, "resources.json", broken)
    problems = "\n".join(_problems(fixtures, manifest))
    assert "body_markdown: file_or_body_required" in problems
    assert "year: required_for_paper" in problems


def test_past_paper_questions_need_an_official_paper_source(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def wrong_source(body: dict[str, Any]) -> None:
        body["questions"][0]["source"] = "TEAM-PLACEHOLDER"

    _edit(fixtures, "past_paper_questions.json", wrong_source)
    assert any("needs an OFFICIAL_PAPER source" in p for p in _problems(fixtures, manifest))


def test_an_official_paper_source_cannot_back_ordinary_content(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def official(body: dict[str, Any]) -> None:
        body["questions"][0]["source"] = "PAPER-2021"

    _edit(fixtures, "questions_mcq.json", official)
    problems = _problems(fixtures, manifest)
    assert any(
        "is OFFICIAL_PAPER, which only papers and past-paper questions" in p for p in problems
    )


def test_a_past_paper_year_and_number_are_checked_and_not_repeated(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def copy_number(body: dict[str, Any]) -> None:
        body["questions"][1]["past_paper"] = dict(body["questions"][0]["past_paper"])
        body["questions"][1]["subject"] = body["questions"][0]["subject"]
        body["questions"][1]["topics"] = body["questions"][0]["topics"]

    _edit(fixtures, "past_paper_questions.json", copy_number)
    assert any("repeats the past-paper question key" in p for p in _problems(fixtures, manifest))

    def text_year(body: dict[str, Any]) -> None:
        body["questions"][2]["past_paper"] = {"year": "2021", "question_no": 4}

    second = tmp_path / "second"
    second.mkdir()
    fixtures2, manifest2 = _copy(second)
    _edit(fixtures2, "past_paper_questions.json", text_year)
    with pytest.raises(FixtureError, match="past_paper.year"):
        build(fixtures2, manifest2)


def test_a_question_cannot_use_another_subjects_rubric(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def swap(body: dict[str, Any]) -> None:
        body["questions"][0]["rubric"] = "CA-DESC-1"  # the question is a PA one

    _edit(fixtures, "questions_descriptive.json", swap)
    problems = _problems(fixtures, manifest)
    assert any("rubric 'CA-DESC-1' is for subject 'CA', not 'PA'" in p for p in problems)


def test_unknown_fields_are_refused_not_dropped(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def extra(body: dict[str, Any]) -> None:
        body["questions"][0]["difficulty"] = "would be lost"

    _edit(fixtures, "questions_mcq.json", extra)
    with pytest.raises(FixtureError, match="unknown field.*difficulty.*would be ignored"):
        build(fixtures, manifest)


def test_a_missing_or_unknown_content_set_is_refused(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "lectures.json", lambda body: body["_meta"].pop("set"))
    with pytest.raises(FixtureError, match="lectures.json: _meta.set must be one of"):
        build(fixtures, manifest)


def test_real_and_placeholder_files_cannot_be_mixed(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "lectures.json", lambda body: body["_meta"].__setitem__("set", "real"))
    problems = _problems(fixtures, manifest)
    assert any("mix placeholder and real content" in p for p in problems)


def test_files_saved_with_a_byte_order_mark_are_read(tmp_path: Path) -> None:
    """Excel's "CSV UTF-8" and some editors add a BOM; it used to stop the import."""
    fixtures, manifest = _copy(tmp_path)
    for path in [*fixtures.glob("*.json"), manifest]:
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8-sig")
    assert (manifest.read_bytes()[:3]) == b"\xef\xbb\xbf"
    assert build(fixtures, manifest).documents["sources"]


def test_all_problems_are_reported_together(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)

    def two_mistakes(body: dict[str, Any]) -> None:
        body["questions"].append(dict(body["questions"][0]))
        body["questions"].append(dict(body["questions"][1]))

    _edit(fixtures, "questions_mcq.json", two_mistakes)
    assert len(_problems(fixtures, manifest)) == 2


# ---- draft by default (SRS 3.4: only PUBLISHED reaches learners) ---------------


def test_imported_content_is_a_draft_with_nobody_named_as_reviewer() -> None:
    data = build().documents
    for collection in CONTENT:
        assert {d["status"] for d in data[collection]} == {"DRAFT"}
    assert all(d["reviewer_id"] is None and d["published_at"] is None for d in data["resources"])
    assert all(
        d["approved_by"] is None and d["approved_at"] is None for d in data["rubric_versions"]
    )
    assert all(d["reviewer_id"] is None for d in data["sources"])


def test_publish_is_the_only_way_to_get_published_content() -> None:
    data = build(publish=True).documents
    for collection in CONTENT:
        assert {d["status"] for d in data[collection]} == {"PUBLISHED"}
    assert all(d["reviewer_id"] is not None for d in data["sources"])


def test_real_content_can_never_be_published_by_the_import(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    _make_real(fixtures, manifest)
    before = _snapshot(fresh)
    with pytest.raises(seed.ImportRefusedError, match="only for the placeholder demo data"):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest, publish=True)
    assert _snapshot(fresh) == before
    report = seed.seed(fresh, fixtures=fixtures, manifest=manifest)  # as a draft it is fine
    assert report.seed_set == "real"
    for collection in CONTENT:
        assert _statuses(fresh, collection) == {"DRAFT"}


def test_draft_content_is_invisible_to_students_until_approved(fresh) -> None:
    seed.seed(fresh)
    assert fresh.question_versions.count_documents({"status": "PUBLISHED"}) == 0
    assert fresh.subjects.find_one({"code": "PA"})["available_content_count"] == 0


# ---- dry run ---------------------------------------------------------------


def test_a_dry_run_writes_nothing_and_matches_the_real_run(fresh) -> None:
    before = _snapshot(fresh)
    dry = seed.seed(fresh, dry_run=True)
    assert _snapshot(fresh) == before == {}
    assert fresh.list_collection_names() == []  # not even an index was created
    real = seed.seed(fresh)
    assert dry.rows == real.rows
    assert dry.rows["question_versions"]["new"] == 58
    assert all(fresh[name].count_documents({}) == row["new"] for name, row in real.rows.items())


def test_a_dry_run_on_a_filled_database_matches_the_repeat_run(fresh) -> None:
    seed.seed(fresh)
    before = _snapshot(fresh)
    dry = seed.seed(fresh, dry_run=True)
    assert _snapshot(fresh) == before
    again = seed.seed(fresh)
    assert dry.rows == again.rows
    assert all(row["new"] == row["updated"] == 0 for row in again.rows.values())
    assert again.writes == 0


def test_a_dry_run_reports_the_same_file_errors_as_a_real_run(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"].append(dict(b["questions"][0])))
    with pytest.raises(FixtureError):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    with pytest.raises(FixtureError):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert fresh.list_collection_names() == []


# ---- repeat imports and stable ids -------------------------------------------


def test_repeat_imports_keep_the_same_ids_and_change_nothing(fresh) -> None:
    seed.seed(fresh)
    first = _snapshot(fresh)
    seed.seed(fresh)
    seed.seed(fresh)
    assert _snapshot(fresh) == first


def test_a_changed_draft_is_updated_in_place_with_the_same_id(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    ids = {d["_id"] for d in fresh.question_versions.find({}, {"_id": 1})}

    def reword(body: dict[str, Any]) -> None:
        body["questions"][0]["prompt"] = "A corrected prompt for the first question."

    _edit(fixtures, "questions_mcq.json", reword)
    report = seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert report.rows["question_versions"]["updated"] == 1
    assert {d["_id"] for d in fresh.question_versions.find({}, {"_id": 1})} == ids
    assert (
        fresh.question_versions.count_documents(
            {"prompt": "A corrected prompt for the first question."}
        )
        == 1
    )


def test_a_record_removed_from_a_file_stays_and_is_reported(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    _edit(fixtures, "questions_mcq.json", lambda body: body["questions"].pop())
    dry = seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    assert dry.rows["question_versions"]["not_in_files"] == 1
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert fresh.question_versions.count_documents({}) == 58  # nothing is deleted


def test_existing_accounts_are_never_touched(fresh) -> None:
    seed.seed(fresh)
    fresh.users.update_one(
        {"email_normalized": "student1@example.test"}, {"$set": {"password_hash": "mine"}}
    )
    seed.seed(fresh)
    assert (
        fresh.users.find_one({"email_normalized": "student1@example.test"})["password_hash"]
        == "mine"
    )


# ---- never overwrite approved work -----------------------------------------


def _approve_one_question(db: Any) -> Any:
    document = db.question_versions.find_one({"type": "MCQ"})
    db.question_versions.update_one(
        {"_id": document["_id"]}, {"$set": {"status": "PUBLISHED", "revision": 2}}
    )
    return document["_id"]


def test_an_approved_record_is_not_overwritten_when_the_file_changed(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    approved = _approve_one_question(fresh)
    key = fresh.question_versions.find_one({"_id": approved})["prompt"]
    _edit(
        fixtures,
        "questions_mcq.json",
        lambda b: [q.update(prompt="Changed in the file") for q in b["questions"]],
    )
    before = _snapshot(fresh)

    dry = seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    assert len(dry.conflicts) == 1 and str(approved) in dry.conflicts[0]
    with pytest.raises(seed.ImportRefusedError) as refused:
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert any(str(approved) in p for p in refused.value.problems)
    assert _snapshot(fresh) == before  # not even the other 29 changed drafts were written
    assert fresh.question_versions.find_one({"_id": approved})["prompt"] == key


def test_approval_survives_a_repeat_import_of_unchanged_files(fresh) -> None:
    seed.seed(fresh)
    approved = _approve_one_question(fresh)
    report = seed.seed(fresh)
    assert report.writes == 0 and not report.conflicts
    stored = fresh.question_versions.find_one({"_id": approved})
    assert stored["status"] == "PUBLISHED" and stored["revision"] == 2


def test_a_withdrawn_or_edited_record_is_protected_too(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    resource = fresh.resources.find_one({"type": "NOTE"})
    fresh.resources.update_one({"_id": resource["_id"]}, {"$set": {"status": "WITHDRAWN"}})
    _edit(
        fixtures,
        "resources.json",
        lambda b: [r.update(title=r["title"] + " (edited)") for r in b["resources"]],
    )
    dry = seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    assert any("WITHDRAWN" in c for c in dry.conflicts)


def test_content_that_belongs_to_the_other_set_is_not_mixed_in(tmp_path: Path, fresh) -> None:
    seed.seed(fresh)  # placeholder
    fixtures, manifest = _copy(tmp_path)
    _make_real(fixtures, manifest)
    dry = seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    assert any("already holds 'placeholder' content" in c for c in dry.conflicts)
    with pytest.raises(seed.ImportRefusedError):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)


def test_a_subject_code_taken_by_another_record_is_a_conflict_not_a_crash(fresh) -> None:
    seed.seed(fresh)
    pa = fresh.subjects.find_one({"code": "PA"})
    fresh.subjects.delete_one({"_id": pa["_id"]})
    fresh.subjects.insert_one({**pa, "_id": ObjectId()})  # same code, other id
    dry = seed.seed(fresh, dry_run=True)
    assert any("clashes with another stored record" in c for c in dry.conflicts)


def test_publishing_the_placeholder_demo_promotes_untouched_drafts(fresh) -> None:
    seed.seed(fresh)
    report = seed.seed(fresh, publish=True)
    assert report.rows["question_versions"]["updated"] == 58
    for collection in CONTENT:
        assert _statuses(fresh, collection) == {"PUBLISHED"}
    assert fresh.subjects.find_one({"code": "PA"})["available_content_count"] > 0
    assert seed.seed(fresh, publish=True).writes == 0


# ---- reset guard --------------------------------------------------------------


def test_only_demo_and_test_databases_count_as_disposable() -> None:
    assert seed.is_disposable("css_compass_demo") and seed.is_disposable("x_test")
    for name in ("css_compass", "css_compass_demo2", "demo", "production"):
        assert not seed.is_disposable(name), name
    assert not seed.is_disposable("css_compass_dev")


def test_reset_needs_the_database_name_typed_back(fresh) -> None:
    seed.seed(fresh)
    before = _snapshot(fresh)
    with pytest.raises(seed.ImportRefusedError, match="--confirm-reset"):
        seed.seed(fresh, reset=True)
    with pytest.raises(seed.ImportRefusedError, match="--confirm-reset"):
        seed.seed(fresh, reset=True, confirm_reset="something_else_test")
    assert _snapshot(fresh) == before


def test_reset_refuses_a_database_with_a_real_account(fresh) -> None:
    seed.seed(fresh)
    fresh.users.insert_one({"email_normalized": "someone@gmail.com", "role": "STUDENT"})
    before = _snapshot(fresh)
    with pytest.raises(seed.ImportRefusedError, match="not a demo account"):
        seed.seed(fresh, reset=True, confirm_reset=fresh.name)
    with pytest.raises(seed.ImportRefusedError, match="not a demo account"):
        seed.seed(fresh, reset=True, confirm_reset=fresh.name, dry_run=True)
    assert _snapshot(fresh) == before


def test_reset_on_a_disposable_database_with_demo_accounts_only_works(fresh) -> None:
    seed.seed(fresh)
    fresh.resources.insert_one({"title": "left over", "status": "DRAFT"})
    dry = seed.seed(fresh, reset=True, confirm_reset=fresh.name, dry_run=True)
    assert fresh.resources.count_documents({"title": "left over"}) == 1  # dry run drops nothing
    real = seed.seed(fresh, reset=True, confirm_reset=fresh.name)
    assert dry.rows == real.rows
    assert fresh.resources.count_documents({"title": "left over"}) == 0


def test_a_bad_file_never_causes_a_reset(tmp_path: Path, fresh) -> None:
    seed.seed(fresh)
    before = _snapshot(fresh)
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"].append(dict(b["questions"][0])))
    with pytest.raises(FixtureError):
        seed.seed(fresh, reset=True, confirm_reset=fresh.name, fixtures=fixtures, manifest=manifest)
    assert _snapshot(fresh) == before


def test_reset_is_refused_on_a_database_not_marked_disposable(monkeypatch, capsys) -> None:
    """Even with the name typed back. The handle is for a name that does not exist."""
    live = get_client()["css_compass_live"]
    with pytest.raises(seed.ImportRefusedError, match="not marked as disposable"):
        seed.seed(live, reset=True, confirm_reset="css_compass_live", dry_run=True)
    monkeypatch.setattr(seed, "get_db", lambda: live)
    assert seed.main(["--reset", "--confirm-reset", "css_compass_live"]) == 1
    assert "not marked as disposable" in capsys.readouterr().err


# ---- no partial writes -----------------------------------------------------------


def test_a_failing_write_is_undone_completely(tmp_path: Path, fresh, monkeypatch) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)  # drafts in place
    _edit(
        fixtures,
        "questions_mcq.json",
        lambda b: b["questions"][0].update(prompt="A new prompt for the first."),
    )
    _edit(
        fixtures,
        "resources.json",
        lambda b: b["resources"][0].update(title="A new title for note one"),
    )
    before = _snapshot(fresh)

    real_bulk = type(fresh.question_versions).bulk_write
    failed_once: list[int] = []

    def fail_on_questions(self: Any, requests: Any, *args: Any, **kwargs: Any) -> Any:
        if self.name == "question_versions" and not failed_once:
            failed_once.append(1)
            real_bulk(self, list(requests)[:1], *args, **kwargs)  # one write lands, then it dies
            raise RuntimeError("disk full")
        return real_bulk(self, requests, *args, **kwargs)

    monkeypatch.setattr(type(fresh.question_versions), "bulk_write", fail_on_questions)
    with pytest.raises(seed.ImportFailedError, match="nothing was kept") as failed:
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert failed.value.rolled_back
    monkeypatch.undo()
    assert _snapshot(fresh) == before


def test_a_failing_first_import_leaves_no_new_records(fresh, monkeypatch) -> None:
    real_bulk = type(fresh.resources).bulk_write

    def fail_on_resources(self: Any, requests: Any, *args: Any, **kwargs: Any) -> Any:
        if self.name == "resources":
            raise RuntimeError("connection lost")
        return real_bulk(self, requests, *args, **kwargs)

    monkeypatch.setattr(type(fresh.resources), "bulk_write", fail_on_resources)
    with pytest.raises(seed.ImportFailedError):
        seed.seed(fresh)
    monkeypatch.undo()
    for name in ("users", "subjects", "topics", "sources", "rubric_versions", "resources"):
        assert fresh[name].count_documents({}) == 0, name
    seed.seed(fresh)  # and the same import works afterwards
    assert fresh.question_versions.count_documents({}) == 58


def test_a_failure_after_the_writes_undoes_them_and_the_counts(fresh, monkeypatch) -> None:
    seed.seed(fresh)
    before = _snapshot(fresh)
    refresh = seed._refresh_content_counts
    calls: list[int] = []

    def fail_once(db: Any) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("counts failed")
        refresh(db)

    monkeypatch.setattr(seed, "_refresh_content_counts", fail_once)
    with pytest.raises(seed.ImportFailedError, match="nothing was kept"):
        seed.seed(fresh, publish=True)
    monkeypatch.undo()
    assert len(calls) == 2  # the counts were worked out again after the undo
    assert _snapshot(fresh) == before


def test_a_short_key_can_declare_a_tolerance_and_a_bad_one_is_refused(tmp_path: Path) -> None:
    """A1.12 (issue 44): the import accepts `tolerance` under the same rules as API-29."""
    fixtures, manifest = _copy(tmp_path)

    def tolerant(body: dict[str, Any]) -> None:
        body["questions"][10]["tolerance"] = 0.5  # GSA-SHORT-3, accepted answer "42"

    _edit(fixtures, "questions_mock_paper.json", tolerant)
    keys = [q["key"] for q in build(fixtures, manifest).documents["question_versions"]]
    assert {"accepted_answers": ["42"], "tolerance": 0.5} in keys
    assert {"accepted_answers": ["Na"]} in keys  # undeclared: no tolerance field stored

    second = tmp_path / "second"
    second.mkdir()
    fixtures2, manifest2 = _copy(second)
    _edit(fixtures2, "questions_mock_paper.json", lambda b: b["questions"][10].update(tolerance=50))
    with pytest.raises(FixtureError, match="tolerance must be smaller than 42"):
        build(fixtures2, manifest2)


# ---- A1.14: an optional MCQ explanation ----------------------------------------------------


def _mcq_keys(fixtures: Path, manifest: Path) -> list[dict[str, Any]]:
    documents = build(fixtures, manifest).documents["question_versions"]
    return [d["key"] for d in documents if d["type"] == "MCQ"]


def test_an_mcq_explanation_is_imported_into_the_key_and_left_out_when_absent(
    tmp_path: Path,
) -> None:
    fixtures, manifest = _copy(tmp_path)
    reason = "Synthetic reason for the third question."
    base = _mcq_keys(fixtures, manifest)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"][2].update(explanation=reason))
    keys = _mcq_keys(fixtures, manifest)
    added = [k for k in keys if k not in base]
    assert added == [{"option_id": "B", "explanation": reason}]
    # The placeholder set explains two questions; every other key keeps its exact old shape.
    assert sum("explanation" in k for k in keys) == sum("explanation" in k for k in base) + 1
    assert all(set(k) == {"option_id"} for k in keys if "explanation" not in k)


def test_a_null_explanation_is_the_same_as_none(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    base = _mcq_keys(fixtures, manifest)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"][3].update(explanation=None))
    assert _mcq_keys(fixtures, manifest) == base


@pytest.mark.parametrize(
    ("value", "message"),
    [("", "at least 1"), ("   ", "at least 1"), ("x" * 2001, "at most 2000"), (7, "string")],
    ids=["empty", "blank", "long", "number"],
)
def test_a_bad_mcq_explanation_names_the_file_and_key(tmp_path: Path, value, message) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"][0].update(explanation=value))
    with pytest.raises(FixtureError, match=rf"questions_mcq.json MCQ-01: .*explanation.*{message}"):
        build(fixtures, manifest)


def test_only_an_mcq_may_carry_an_explanation(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(
        fixtures, "questions_mock_paper.json", lambda b: b["questions"][10].update(explanation="x")
    )
    with pytest.raises(FixtureError, match="unknown field.*explanation.*would be ignored"):
        build(fixtures, manifest)
    second = tmp_path / "second"
    second.mkdir()
    fixtures2, manifest2 = _copy(second)
    _edit(
        fixtures2, "questions_descriptive.json", lambda b: b["questions"][0].update(explanation="x")
    )
    with pytest.raises(FixtureError, match="unknown field.*explanation.*would be ignored"):
        build(fixtures2, manifest2)


def test_an_explanation_added_to_a_draft_updates_it(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"][2].update(explanation="Why."))
    report = seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert report.rows["question_versions"]["updated"] == 1
    third = fresh.question_versions.find_one({"prompt": {"$regex": "counter-argument"}})
    assert third["key"] == {"option_id": "B", "explanation": "Why."}
    assert third["revision"] == 1 and third["status"] == "DRAFT"


def test_an_explanation_added_to_an_approved_question_is_a_conflict(tmp_path: Path, fresh) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    first = fresh.question_versions.find_one({"prompt": {"$regex": "thesis statement"}})
    fresh.question_versions.update_one(
        {"_id": first["_id"]}, {"$set": {"status": "PUBLISHED", "revision": 2}}
    )
    _edit(fixtures, "questions_mcq.json", lambda b: b["questions"][0].update(explanation="Why."))
    before = _snapshot(fresh)
    dry = seed.seed(fresh, fixtures=fixtures, manifest=manifest, dry_run=True)
    assert len(dry.conflicts) == 1 and str(first["_id"]) in dry.conflicts[0]
    with pytest.raises(seed.ImportRefusedError):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert _snapshot(fresh) == before


# ---- A1.15: optional book author and chapters ----------------------------------------------


def _book(body: dict[str, Any]) -> dict[str, Any]:
    return next(r for r in body["resources"] if r["key"] == "RES-PA-BOOK")


def test_a_book_without_author_or_chapters_imports_unchanged_with_a_warning(
    tmp_path: Path,
) -> None:
    fixtures, manifest = _copy(tmp_path)
    data = build(fixtures, manifest)
    book = next(d for d in data.documents["resources"] if d["type"] == "BOOK")
    assert "author" not in book and "chapters" not in book
    assert any("RES-PA-BOOK" in w and "no author or chapters recorded" in w for w in data.warnings)


def test_author_and_chapters_are_imported_and_a_chapter_with_no_pages_has_none(
    tmp_path: Path,
) -> None:
    fixtures, manifest = _copy(tmp_path)

    def fill(body: dict[str, Any]) -> None:
        _book(body).update(
            author="Synthetic Author",
            chapters=[{"title": "One", "pages": "1-9"}, {"title": "Two"}],
        )

    _edit(fixtures, "resources.json", fill)
    data = build(fixtures, manifest)
    book = next(d for d in data.documents["resources"] if d["type"] == "BOOK")
    assert book["author"] == "Synthetic Author"
    assert book["chapters"] == [{"title": "One", "pages": "1-9"}, {"title": "Two"}]
    assert not any("RES-PA-BOOK" in w for w in data.warnings)


def test_only_the_missing_detail_is_named_in_the_warning(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "resources.json", lambda b: _book(b).update(author="Synthetic Author"))
    data = build(fixtures, manifest)
    assert any("RES-PA-BOOK: no chapters recorded" in w for w in data.warnings)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"author": ""}, "author"),
        ({"author": "   "}, "author"),
        ({"author": "x" * 201}, "author"),
        ({"author": 5}, "author"),
        ({"chapters": []}, "chapters"),
        ({"chapters": ["One"]}, "chapters.0"),
        ({"chapters": [{"title": ""}]}, "chapters.0.title"),
        ({"chapters": [{"title": "One", "number": 1}]}, "chapters.0.number"),
        ({"chapters": [{"title": "One", "pages": ""}]}, "chapters.0.pages"),
    ],
)
def test_bad_author_or_chapters_name_the_file_and_key(tmp_path: Path, change, message) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "resources.json", lambda b: _book(b).update(change))
    with pytest.raises(FixtureError, match=rf"resources.json RES-PA-BOOK: .*{message}"):
        build(fixtures, manifest)


def test_chapters_on_anything_but_a_book_are_a_problem_but_an_author_is_fine(
    tmp_path: Path,
) -> None:
    fixtures, manifest = _copy(tmp_path)

    def note(body: dict[str, Any]) -> dict[str, Any]:
        return next(r for r in body["resources"] if r["type"] == "NOTE")

    _edit(fixtures, "resources.json", lambda b: note(b).update(author="A. Writer"))
    assert any(
        d.get("author") == "A. Writer" for d in build(fixtures, manifest).documents["resources"]
    )

    _edit(fixtures, "resources.json", lambda b: note(b).update(chapters=[{"title": "One"}]))
    assert any("chapters: not_allowed_for_type" in p for p in _problems(fixtures, manifest))


def test_a_lecture_cannot_carry_an_author_field(tmp_path: Path) -> None:
    fixtures, manifest = _copy(tmp_path)
    _edit(fixtures, "lectures.json", lambda b: b["lectures"][0].update(author="X"))
    with pytest.raises(FixtureError, match="unknown field.*author.*would be ignored"):
        build(fixtures, manifest)


def test_details_added_to_a_draft_book_update_it_and_to_an_approved_one_conflict(
    tmp_path: Path, fresh
) -> None:
    fixtures, manifest = _copy(tmp_path)
    seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    _edit(fixtures, "resources.json", lambda b: _book(b).update(author="Synthetic Author"))
    report = seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert report.rows["resources"]["updated"] == 1
    stored = fresh.resources.find_one({"type": "BOOK"})
    assert stored["author"] == "Synthetic Author" and stored["status"] == "DRAFT"

    fresh.resources.update_one(
        {"_id": stored["_id"]}, {"$set": {"status": "PUBLISHED", "revision": 2}}
    )
    _edit(fixtures, "resources.json", lambda b: _book(b).update(author="Changed Author"))
    before = _snapshot(fresh)
    with pytest.raises(seed.ImportRefusedError):
        seed.seed(fresh, fixtures=fixtures, manifest=manifest)
    assert _snapshot(fresh) == before
