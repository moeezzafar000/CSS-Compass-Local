"""The demo content loader: batch folders on top of the placeholder demo (decision D32).

All batch content here is made up. Databases end in _test.
"""

import json
from pathlib import Path

import pytest

from scripts import demo_reset, load_content
from scripts.seed_build import FixtureError, stable_id
from scripts.seed_plan import make_plan

SOURCES = (
    "key,publisher,title,url,access_date,permission_basis,source_kind\n"
    "SRC-BATCH,CSS Compass AI,Synthetic drafts,,2026-12-26,Made up for a test,TEAM_AUTHORED\n"
)


def _write(folder: Path, name: str, field: str, items: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    body = {"_meta": {"set": "real"}, field: items}
    (folder / name).write_text(json.dumps(body), encoding="utf-8")


def _batch(root: Path, name: str = "b1", *, approved: bool = True, key: str = "T-1") -> Path:
    folder = root / name
    _write(
        folder,
        "resources.json",
        "resources",
        [
            {
                "key": f"RES-{key}",
                "type": "NOTE",
                "title": f"Synthetic note {key}",
                "subject": "PA",
                "topics": ["PA-01"],
                "source": "SRC-BATCH",
                "body_markdown": "# Synthetic\n\nMade-up text.",
            }
        ],
    )
    _write(
        folder,
        "questions_mcq.json",
        "questions",
        [
            {
                "key": f"MCQ-{key}",
                "subject": "PA",
                "topics": ["PA-01"],
                "source": "SRC-BATCH",
                "prompt": f"Synthetic question {key}?",
                "options": [{"id": "A", "text": "one"}, {"id": "B", "text": "two"}],
                "correct": "A",
                "max_mark": 1,
                "explanation": "Because.",
            }
        ],
    )
    (folder / "sources.csv").write_text(SOURCES, encoding="utf-8")
    if approved:
        (folder / "approval.json").write_text(
            json.dumps(
                {
                    "approved_by": "A Person",
                    "approved_on": "2026-12-27",
                    "statement": "batch go-ahead, no item review.",
                }
            ),
            encoding="utf-8",
        )
    return folder


@pytest.fixture
def demo(db, storage_dir: Path, ledger_copy: Path, capsys):
    assert demo_reset.main(["--confirm-reset", db.name]) == 0
    capsys.readouterr()
    return db


def test_an_approved_batch_is_published_and_replaces_placeholders(demo, tmp_path, capsys) -> None:
    _batch(tmp_path)

    assert load_content.main(["--batches", str(tmp_path)]) == 0

    note = demo.resources.find_one({"_id": stable_id("resource", "RES-T-1")})
    mcq = demo.question_versions.find_one({"_id": stable_id("question_version", "MCQ-T-1")})
    assert note["status"] == mcq["status"] == "PUBLISHED"
    assert note["seed_set"] == "real" and note["published_at"] is not None
    # The approval statement, with its limits, is on the audit record of each item.
    reasons = {e["reason"] for e in demo.audit_events.find({"entity_id": note["_id"]})}
    assert reasons == {"Approved by A Person on 2026-12-27: batch go-ahead, no item review."}

    # No "[Placeholder]" text is left for students, and placeholder PA MCQs are withdrawn.
    published = {"status": "PUBLISHED"}
    label = {"$regex": r"\[Placeholder\]"}
    assert demo.resources.count_documents({**published, "title": label}) == 0
    assert demo.question_versions.count_documents({**published, "prompt": label}) == 0
    pa = stable_id("subject", "PA")
    pa_mcqs = demo.question_versions.find({**published, "subject_id": pa, "type": "MCQ"})
    assert [q["_id"] for q in pa_mcqs] == [mcq["_id"]]
    # Subjects the batch brought no MCQs for keep theirs, and the written question stays.
    ca = stable_id("subject", "CA")
    assert demo.question_versions.count_documents({**published, "subject_id": ca, "type": "MCQ"})
    written = demo.question_versions.find_one({"_id": stable_id("question_version", "PA-DESC-1")})
    assert written["status"] == "PUBLISHED"
    topic = demo.topics.find_one({"code": "PA-01"})
    live = {**published, "topic_ids": topic["_id"]}
    assert topic["available_content_count"] == sum(
        demo[c].count_documents(live) for c in ("resources", "question_versions")
    )


def test_running_again_changes_nothing(demo, tmp_path, capsys) -> None:
    _batch(tmp_path)
    assert load_content.main(["--batches", str(tmp_path)]) == 0
    events = demo.audit_events.count_documents({})
    capsys.readouterr()

    assert load_content.main(["--batches", str(tmp_path)]) == 0

    assert "published 0; withdrew 0" in capsys.readouterr().out
    assert demo.audit_events.count_documents({}) == events


def test_a_batch_without_approval_stays_draft_and_withdraws_nothing(demo, tmp_path) -> None:
    _batch(tmp_path, approved=False)
    before = demo.resources.count_documents({"status": "PUBLISHED"})

    assert load_content.main(["--batches", str(tmp_path)]) == 0

    note = demo.resources.find_one({"_id": stable_id("resource", "RES-T-1")})
    assert note["status"] == "DRAFT" and note["reviewer_id"] is None
    assert demo.resources.count_documents({"status": "PUBLISHED"}) == before


def test_dry_run_writes_nothing(demo, tmp_path, capsys) -> None:
    _batch(tmp_path)

    assert load_content.main(["--dry-run", "--batches", str(tmp_path)]) == 0

    assert "DRY RUN" in capsys.readouterr().out
    assert demo.resources.find_one({"_id": stable_id("resource", "RES-T-1")}) is None
    assert demo.sources.find_one({"_id": stable_id("source", "SRC-BATCH")}) is None


def test_no_batches_is_not_an_error(db, tmp_path, capsys) -> None:
    assert load_content.main(["--batches", str(tmp_path / "missing")]) == 0
    assert "nothing to load" in capsys.readouterr().out


def test_an_item_edited_in_the_app_is_not_overwritten(demo, tmp_path, capsys) -> None:
    folder = _batch(tmp_path)
    assert load_content.main(["--batches", str(tmp_path)]) == 0
    text = (folder / "resources.json").read_text(encoding="utf-8")
    (folder / "resources.json").write_text(text.replace("Made-up text.", "Changed."), "utf-8")

    assert load_content.main(["--batches", str(tmp_path)]) == 1

    assert "will not be overwritten" in capsys.readouterr().err


def test_a_database_with_a_real_account_is_refused(demo, tmp_path, capsys) -> None:
    _batch(tmp_path)
    demo.users.insert_one({"email_normalized": "real.person@gmail.test", "status": "ACTIVE"})

    assert load_content.main(["--batches", str(tmp_path)]) == 1

    assert "not a demo account" in capsys.readouterr().err
    assert demo.resources.find_one({"_id": stable_id("resource", "RES-T-1")}) is None


def test_a_misnamed_file_is_refused(demo, tmp_path, capsys) -> None:
    folder = _batch(tmp_path)
    (folder / "questions_mcqs.json").write_text("{}")

    assert load_content.main(["--batches", str(tmp_path)]) == 1

    assert "unknown file(s) questions_mcqs.json" in capsys.readouterr().err


def test_a_key_repeated_across_batches_is_refused(demo, tmp_path, capsys) -> None:
    _batch(tmp_path, "b1")
    _batch(tmp_path, "b2")

    assert load_content.main(["--batches", str(tmp_path)]) == 1

    assert "repeats a key from b1" in capsys.readouterr().err


def test_two_batches_may_share_a_source_row(demo, tmp_path) -> None:
    _batch(tmp_path, "b1", key="T-1")
    _batch(tmp_path, "b2", key="T-2")

    assert load_content.main(["--batches", str(tmp_path)]) == 0


def test_the_ordinary_import_still_refuses_to_mix_sets(demo) -> None:
    documents = {"resources": []}
    assert make_plan(demo, documents, "real", publish=False).conflicts
    assert not make_plan(demo, documents, "real", publish=False, mixed=True).conflicts


def test_a_bad_approval_file_is_refused(tmp_path) -> None:
    from scripts.content_batch import read_batches

    folder = _batch(tmp_path)
    (folder / "approval.json").write_text('{"approved_by": "A Person"}')
    with pytest.raises(FixtureError, match="needs exactly"):
        read_batches(tmp_path)


def _paper(folder: Path, title: str) -> None:
    item = {
        "key": "PAPER-T",
        "type": "PAPER",
        "title": title,
        "subject": "PA",
        "topics": ["PA-01"],
        "source": "SRC-BATCH",
        "year": 2021,
        "body_markdown": "Made-up topic summaries.",
    }
    _write(folder, "resources.json", "resources", [item])


def test_a_labelled_third_party_paper_is_listed_but_not_as_official(demo, tmp_path) -> None:
    folder = _batch(tmp_path)
    _paper(folder, "Synthetic 2021 (third-party copy, not confirmed by FPSC)")

    assert load_content.main(["--batches", str(tmp_path)]) == 0

    paper = demo.resources.find_one({"_id": stable_id("resource", "PAPER-T")})
    assert paper["type"] == "PAPER" and paper["status"] == "PUBLISHED"
    assert demo.sources.find_one({"_id": paper["source_id"]})["source_kind"] == "TEAM_AUTHORED"


def test_an_unlabelled_paper_still_needs_an_official_source(demo, tmp_path, capsys) -> None:
    _paper(_batch(tmp_path), "Synthetic 2021")

    assert load_content.main(["--batches", str(tmp_path)]) == 1

    assert "needs an OFFICIAL_PAPER source" in capsys.readouterr().err


def test_concept_links_reach_the_batch_note_and_are_reported(demo, tmp_path, capsys) -> None:
    """D40: a rubric concept linked to a batch note by key reaches it once it is published; a
    link to a withdrawn placeholder note is reported."""
    _batch(tmp_path, key="PA-01-NOTE-1")  # the real note key RES-PA-01-NOTE-1
    assert load_content.main(["--batches", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    linked, reached, dangling = load_content.concept_links(demo)
    assert f"Concept links: {reached} of {linked} linked points reach a published note." in out
    # PA-DESC-1 c1 (placeholder note withdrawn, batch note published) is reached.
    rubric = demo.rubric_versions.find_one({"_id": stable_id("rubric_version", "PA-DESC-1")})
    note = stable_id("resource", "RES-PA-01-NOTE-1")
    assert note in rubric["concepts"][0]["resource_ids"]
    assert demo.resources.find_one({"_id": note})["status"] == "PUBLISHED"
    assert any(str(stable_id("resource", "RES-PA-NOTE")) in line for line in dangling)
    assert all(str(note) not in line for line in dangling)
    assert 0 < reached < linked  # other real notes are not in this test batch
