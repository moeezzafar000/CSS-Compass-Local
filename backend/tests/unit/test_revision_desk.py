"""Regressions for private revisions, reading-specific prompts and the rehearsal clock."""
import json
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from app.errors import AppError
from app.schemas.results import ConceptResult, Gap, ResultItem
from app.services import learner_view, revision_preview, mock_papers
from app.services.attempt_timer import is_past_deadline
from app.services.claim_checks import ADVICE, CHECKS, conflicts, supported_checks
from scripts.catalogue import DATA, describe_change
from scripts.pilot_pairs import PAIRS


@pytest.mark.parametrize("pair,rule", list(zip(PAIRS, CHECKS, strict=True)))
def test_pilot_sources_and_counterexamples(pair, rule):
    _, wrong, right = pair
    label, source, anchor, _, flag = rule
    entries = json.loads((DATA / "base.json").read_text(encoding="utf8"))["resources"]
    reading = next(row for row in entries if row["title"] == source)
    assert anchor in reading["body_markdown"]
    assert flag in conflicts(label, wrong)
    assert flag not in conflicts(label, right)
    assert not conflicts("Unrelated exercise", wrong)
    assert not conflicts(label, "It is false that " + wrong)
    assert not conflicts(label, wrong[:-1] + "?")
    assert list(supported_checks(wrong, title=source)) == [(flag, anchor)]


def test_warning_preserves_original_unicode_offsets_and_rejects_private_messages(monkeypatch):
    original = "The Lahore Resolution was adopted in 1940."
    wrong = "Yet it was passed in 1957."
    answer = original + " 🖊\r\n" + wrong
    concept = ConceptResult(id="c", description="private target", status="uncertain",
        start=0, end=len(original), warning_start=answer.index(wrong), warning_end=len(answer),
        caution=True, resource_links=[{"id":str(ObjectId()), "title":"Withdrawn"}])
    gap = Gap(concept_id="c", description="private target", status="uncertain",
              message=ADVICE["event_conflict"])
    item = ResultItem(question_id="q", type="DESCRIPTIVE", method="SEMANTIC_FEEDBACK",
                      answer_text=answer, item_status="FEEDBACK_READY", max_mark=20, mark=None,
                      concepts=[concept], gaps=[gap], index_status="ABSTAINED")
    monkeypatch.setattr(learner_view, "_published_links", lambda ids: {})
    public = learner_view.coaching(item)
    assert public["passages"][0]["quote"] == wrong
    assert public["resource_links"] == []
    assert "private target" not in str(public)
    item.gaps[0].message = "Recheck SECRET INTERNAL TEXT"
    assert "SECRET" not in str(learner_view.coaching(item))
    item.concepts[0].warning_end = len(answer) + 1
    assert not learner_view.coaching(item)["passages"]


@pytest.mark.parametrize("attempt", [None, {"status":"IN_PROGRESS"},
    {"status":"COMPLETED", "snapshots":[{"question_id":"q","type":"MCQ"}]},
    {"status":"COMPLETED", "snapshots":[{"question_id":"q","type":"DESCRIPTIVE","practice_only":True}]}])
def test_preview_excludes_other_owners_open_attempts_and_private_keys(monkeypatch, attempt):
    owner = ObjectId()
    def owned(identifier, user_id):
        assert owner == user_id
        return attempt
    monkeypatch.setattr(revision_preview.attempts, "find_owned", owned)
    with pytest.raises(AppError) as err:
        revision_preview.preview(str(ObjectId()), "q", "An edited answer.", owner)
    assert err.value.status == 404


def test_paper_boundary_changes_exclusive_section_without_gap():
    deadline = datetime(2026, 12, 28, 10, tzinfo=UTC)
    before = deadline - timedelta(microseconds=1)
    parts = [dict(key="PART_I",title="Objective",question_ids=["o"],compulsory=True,
                  closes_at=deadline),
             dict(key="PART_II",title="Writing",question_ids=["w"],compulsory=True,
                  opens_after="PART_I")]
    attempt = {"paper":{"sections":parts},"deadline":deadline+timedelta(minutes=150)}
    mock_papers.check_save(attempt, "o", {}, before)
    with pytest.raises(AppError) as err:
        mock_papers.check_save(attempt, "w", {}, before)
    assert err.value.code == "SECTION_NOT_OPEN"
    with pytest.raises(AppError) as err:
        mock_papers.check_save(attempt, "o", {}, deadline)
    assert err.value.code == "SECTION_CLOSED"
    mock_papers.check_save(attempt, "w", {}, deadline)
    assert not is_past_deadline(attempt, attempt["deadline"] - timedelta(microseconds=1))
    assert is_past_deadline(attempt, attempt["deadline"])


def test_catalogue_preview_explains_conflict_without_overwriting():
    existing = {"title":"Edited", "revision":3, "updated_at":"yesterday"}
    row = describe_change("resources", "BOOK", existing, {"title":"Seed", "updated_at":"today"})
    assert row["action"] == "preserve_conflict"
    assert row["fields"] == {"title":{"before":"Edited","after":"Seed"}}
    assert existing["title"] == "Edited"
