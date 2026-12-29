"""M08 search data: resource_chunks sync and filtered cosine search (SRS 4.9.3, FR-041/045)."""

import pytest

from app.ai.errors import ModelUnavailableError
from app.repositories import resource_chunks
from app.services import retrieval
from app.services.retrieval import RetrievalStatus
from scripts import index_resources
from tests.m08_samples import (
    OTHER_SUBJECT,
    OTHER_TOPIC,
    TOPIC,
    BagOfWordsEncoder,
    resource,
)

LAHORE = "The Lahore Resolution was adopted in March 1940. It asked for independent states."
CLIMATE = "Glaciers in the north are melting. Floods in 2022 displaced millions of people."
PILLARS = "Prayer and fasting are two of the five pillars. Zakat is the third."


@pytest.fixture
def chunks_db(db):
    db.drop_collection("resource_chunks")
    resource_chunks.ensure_indexes.cache_clear()
    resource_chunks.ensure_indexes()
    return db


@pytest.fixture
def encoder() -> BagOfWordsEncoder:
    return BagOfWordsEncoder()


def test_chunks_keep_offsets_into_the_original_body(encoder) -> None:
    body = "# Heading\n\n" + " ".join(f"Sentence {i} has a few words." for i in range(40))
    chunks = retrieval.chunk_text(body, encoder)
    assert len(chunks) > 1
    for n, chunk in enumerate(chunks):
        assert chunk.chunk_no == n
        assert body[chunk.start : chunk.end] == chunk.text
        assert chunk.token_count <= retrieval.CHUNK_TOKENS


def test_model_hash_names_the_model_and_the_chunk_size() -> None:
    base = retrieval.model_hash(BagOfWordsEncoder())
    assert base == retrieval.model_hash(BagOfWordsEncoder())
    assert base != retrieval.model_hash(BagOfWordsEncoder(model_id="other"))
    assert base != retrieval.model_hash(BagOfWordsEncoder(max_tokens=64))


def test_sync_indexes_only_published_text(chunks_db, encoder) -> None:
    note = resource(chunks_db, 1, LAHORE)
    resource(chunks_db, 2, CLIMATE, status="DRAFT")
    resource(chunks_db, 3, None, type="PAPER", file_key="papers/x.pdf")  # PDF only, no text
    resource(chunks_db, 4, "Watch this lecture.", type="VIDEO")
    resource(chunks_db, 5, "Question 5: the Lahore Resolution.", type="PAPER")  # asks, not explains
    report = retrieval.sync(encoder)
    assert report.indexed == [str(note)]
    [stored] = list(chunks_db.resource_chunks.find())
    assert stored["resource_id"] == note and stored["revision"] == 1
    assert stored["model_hash"] == retrieval.model_hash(encoder)
    assert LAHORE[stored["start"] : stored["end"]] == stored["text"]
    assert len(stored["vector"]) == 512


def test_sync_leaves_out_a_closing_reference_list(chunks_db, encoder) -> None:
    references = "\n\n## References\n\n- [Lahore Resolution text](https://example.org/lahore)\n"
    resource(chunks_db, 1, LAHORE + references)
    retrieval.sync(encoder)
    [stored] = list(chunks_db.resource_chunks.find())
    assert stored["text"] == LAHORE and stored["start"] == 0


def test_sync_keeps_a_references_section_that_has_more_text_after_it(chunks_db, encoder) -> None:
    body = "## References\n\nThe League adopted it.\n\n## What it asked\n\nIndependent states."
    resource(chunks_db, 1, body)
    retrieval.sync(encoder)
    assert "Independent states." in " ".join(c["text"] for c in chunks_db.resource_chunks.find())


def test_sync_is_repeatable_and_follows_revisions(chunks_db, encoder) -> None:
    note = resource(chunks_db, 1, LAHORE)
    retrieval.sync(encoder)
    again = retrieval.sync(encoder)
    assert again.indexed == [] and again.unchanged == 1
    chunks_db.resources.update_one(
        {"_id": note}, {"$set": {"revision": 2, "body_markdown": CLIMATE}}
    )
    report = retrieval.sync(encoder)
    assert report.indexed == [str(note)]
    assert {c["revision"] for c in chunks_db.resource_chunks.find()} == {2}
    assert retrieval.sync(encoder, rebuild=True).indexed == [str(note)]


def test_withdrawn_resource_disappears_at_once_and_its_chunks_are_removed(
    chunks_db, encoder
) -> None:
    note = resource(chunks_db, 1, LAHORE)
    retrieval.sync(encoder)
    assert retrieval.search("Lahore Resolution 1940", encoder=encoder).hits
    chunks_db.resources.update_one({"_id": note}, {"$set": {"status": "WITHDRAWN"}})
    result = retrieval.search("Lahore Resolution 1940", encoder=encoder)
    assert result.status is RetrievalStatus.INSUFFICIENT_EVIDENCE and result.hits == []
    assert retrieval.sync(encoder).removed == 1
    assert chunks_db.resource_chunks.count_documents({}) == 0


def test_chunks_of_another_model_are_dropped_and_never_searched(chunks_db, encoder) -> None:
    resource(chunks_db, 1, LAHORE)
    retrieval.sync(BagOfWordsEncoder(model_id="old-model"))
    assert retrieval.search("Lahore Resolution 1940", encoder=encoder).hits == []
    report = retrieval.sync(encoder)
    assert report.removed == 1 and len(report.indexed) == 1
    assert retrieval.search("Lahore Resolution 1940", encoder=encoder).hits


def test_search_ranks_by_cosine_and_returns_offsets(chunks_db, encoder) -> None:
    lahore = resource(chunks_db, 1, LAHORE)
    resource(chunks_db, 2, CLIMATE)
    resource(chunks_db, 3, PILLARS)
    retrieval.sync(encoder)
    result = retrieval.search(
        "When was the Lahore Resolution adopted in 1940", encoder=encoder, threshold=0.2
    )
    assert result.status is RetrievalStatus.OK
    top = result.hits[0]
    assert top.resource_id == str(lahore) and top.title == "Synthetic resource 1"
    assert LAHORE[top.start : top.end] == top.excerpt
    assert [h.score for h in result.hits] == sorted((h.score for h in result.hits), reverse=True)
    assert result.best_score == top.score


def test_search_filters_by_topic_and_subject_first(chunks_db, encoder) -> None:
    resource(chunks_db, 1, LAHORE)
    other = resource(chunks_db, 2, LAHORE, topic_ids=[OTHER_TOPIC], subject_id=OTHER_SUBJECT)
    retrieval.sync(encoder)
    query = "Lahore Resolution adopted in March 1940"
    by_topic = retrieval.search(query, topic_id=OTHER_TOPIC, encoder=encoder)
    assert [h.resource_id for h in by_topic.hits] == [str(other)]
    by_subject = retrieval.search(query, subject_id=OTHER_SUBJECT, encoder=encoder)
    assert [h.resource_id for h in by_subject.hits] == [str(other)]
    assert len(retrieval.search(query, topic_id=TOPIC, encoder=encoder).hits) == 1


def test_at_most_five_distinct_resources(chunks_db, encoder) -> None:
    long_body = " ".join([LAHORE] * 30)  # several chunks per resource
    for n in range(1, 8):
        resource(chunks_db, n, long_body)
    retrieval.sync(encoder)
    hits = retrieval.search("Lahore Resolution 1940", encoder=encoder).hits
    assert len(hits) == 5
    assert len({h.resource_id for h in hits}) == 5


def test_below_threshold_is_insufficient_evidence_not_a_weak_guess(chunks_db, encoder) -> None:
    resource(chunks_db, 1, LAHORE)
    retrieval.sync(encoder)
    result = retrieval.search("photosynthesis in green plants", encoder=encoder)
    assert result.status is RetrievalStatus.INSUFFICIENT_EVIDENCE
    assert result.hits == [] and result.best_score is not None
    assert result.best_score < result.threshold


def test_no_chunks_means_insufficient_evidence(chunks_db, encoder) -> None:
    resource(chunks_db, 1, LAHORE)  # published but not indexed yet
    result = retrieval.search("Lahore Resolution", encoder=encoder)
    assert result.status is RetrievalStatus.INSUFFICIENT_EVIDENCE and result.best_score is None


def test_long_query_is_split_not_truncated(chunks_db) -> None:
    encoder = BagOfWordsEncoder(max_tokens=40)
    resource(chunks_db, 1, LAHORE)
    retrieval.sync(encoder)
    query = "Unrelated filler words go here. " * 10 + "The Lahore Resolution of March 1940."
    result = retrieval.search(query, encoder=encoder)
    assert len(encoder.calls[-1]) > 1  # the query was encoded as several windows
    assert result.best_score > 0  # only the last window shares words with the note


def test_blank_query_is_refused(chunks_db, encoder) -> None:
    with pytest.raises(ValueError):
        retrieval.search("   ", encoder=encoder)


def test_without_the_model_nothing_is_built_or_scored(chunks_db, monkeypatch) -> None:
    monkeypatch.setenv("SEMANTIC_MODEL_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    resource(chunks_db, 1, LAHORE)
    with pytest.raises(ModelUnavailableError):
        retrieval.sync()
    with pytest.raises(ModelUnavailableError):
        retrieval.search("Lahore Resolution")
    assert chunks_db.resource_chunks.count_documents({}) == 0


def test_index_script_builds_and_searches(chunks_db, encoder, monkeypatch, capsys) -> None:
    monkeypatch.setattr(retrieval, "get_encoder", lambda: encoder)
    resource(chunks_db, 1, LAHORE)
    index_resources.main([])
    assert "Indexed 1 resources (1 chunks), 0 unchanged" in capsys.readouterr().out
    index_resources.main(["--search", "Lahore Resolution 1940"])
    out = capsys.readouterr().out
    assert out.startswith("OK") and "Synthetic resource 1" in out


def test_index_script_exits_cleanly_without_the_model(chunks_db, monkeypatch) -> None:
    def unavailable():
        raise ModelUnavailableError("SEMANTIC_MODEL_ENABLED is off")

    monkeypatch.setattr(retrieval, "get_encoder", unavailable)
    with pytest.raises(SystemExit, match="Search data not built"):
        index_resources.main([])


# Worker: newly published material is indexed without running the script (M08).


@pytest.fixture
def worker(monkeypatch, encoder):
    from app.worker import __main__ as loop

    monkeypatch.setattr(loop, "_last_search_sync", None)
    monkeypatch.setattr(loop, "_search_progress", None)
    monkeypatch.setattr(retrieval, "get_encoder", lambda: encoder)
    monkeypatch.setattr(loop, "get_encoder", lambda: encoder)  # start-up warm-up
    monkeypatch.setenv("SEMANTIC_MODEL_ENABLED", "true")
    from app.config import get_settings

    get_settings.cache_clear()
    return loop


def test_sync_if_enabled_does_nothing_with_the_model_off(chunks_db, monkeypatch) -> None:
    monkeypatch.setenv("SEMANTIC_MODEL_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    resource(chunks_db, 1, LAHORE)
    assert retrieval.sync_if_enabled() is None
    assert chunks_db.resource_chunks.count_documents({}) == 0


def test_worker_cycle_indexes_new_material_every_30_seconds(chunks_db, worker) -> None:
    resource(chunks_db, 1, LAHORE)
    worker._sync_search_data(now=100.0)
    assert chunks_db.resource_chunks.count_documents({}) == 1
    resource(chunks_db, 2, CLIMATE)
    worker._sync_search_data(now=110.0)  # too soon: waits for the next window
    assert chunks_db.resource_chunks.count_documents({}) == 1
    worker._sync_search_data(now=131.0)
    assert chunks_db.resource_chunks.count_documents({}) == 2


def test_worker_cycle_removes_withdrawn_material(chunks_db, worker) -> None:
    note = resource(chunks_db, 1, LAHORE)
    worker._sync_search_data(now=100.0)
    chunks_db.resources.update_one({"_id": note}, {"$set": {"status": "WITHDRAWN"}})
    worker._sync_search_data(now=200.0)
    assert chunks_db.resource_chunks.count_documents({}) == 0


def test_worker_keeps_running_when_the_model_is_missing(chunks_db, worker, monkeypatch) -> None:
    def unavailable():
        raise ModelUnavailableError("not installed")

    monkeypatch.setattr(retrieval, "get_encoder", unavailable)
    resource(chunks_db, 1, LAHORE)
    worker._sync_search_data(now=100.0)  # logs a warning, raises nothing
    assert chunks_db.resource_chunks.count_documents({}) == 0


def test_worker_once_runs_marking_then_search_sync(chunks_db, worker) -> None:
    resource(chunks_db, 1, LAHORE)
    worker.main(["--once"])
    assert chunks_db.resource_chunks.count_documents({}) == 1


# A1.22: a large batch of new material is indexed a little at a time, so marking is not held up.


class FakeClock:
    """Each reading is one second later: one resource indexed per second."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


def test_sync_with_a_budget_stops_and_goes_on_next_call(chunks_db, encoder) -> None:
    for n, text in enumerate((LAHORE, CLIMATE, PILLARS), start=1):
        resource(chunks_db, n, text)
    first = retrieval.sync(encoder, budget_seconds=0.5, clock=FakeClock())
    assert len(first.indexed) == 1  # the check before the second is 1 s in
    assert first.remaining == 2
    second = retrieval.sync(encoder, budget_seconds=0.5, clock=FakeClock())
    assert len(second.indexed) == 1 and second.remaining == 1
    third = retrieval.sync(encoder, budget_seconds=0.5, clock=FakeClock())
    assert len(third.indexed) == 1 and third.remaining == 0
    assert set(first.indexed + second.indexed + third.indexed) == {
        str(r["_id"]) for r in chunks_db.resources.find()
    }
    assert retrieval.sync(encoder).indexed == []  # all done


def test_sync_with_a_spent_budget_still_indexes_one_resource(chunks_db, encoder) -> None:
    resource(chunks_db, 1, LAHORE)
    resource(chunks_db, 2, CLIMATE)
    report = retrieval.sync(encoder, budget_seconds=0.0, clock=FakeClock())
    assert len(report.indexed) == 1 and report.remaining == 1  # always makes progress


def test_sync_without_a_budget_indexes_everything(chunks_db, encoder) -> None:
    for n, text in enumerate((LAHORE, CLIMATE, PILLARS), start=1):
        resource(chunks_db, n, text)
    report = retrieval.sync(encoder, clock=FakeClock())
    assert len(report.indexed) == 3 and report.remaining == 0


def test_worker_goes_on_next_cycle_while_indexing_is_left(
    chunks_db, worker, monkeypatch, caplog
) -> None:
    for n, text in enumerate((LAHORE, CLIMATE, PILLARS), start=1):
        resource(chunks_db, n, text)
    monkeypatch.setattr(worker, "SEARCH_SYNC_BUDGET_SECONDS", 0.0)  # one resource per cycle
    caplog.set_level("INFO", logger="app.worker")
    worker._sync_search_data(now=100.0)
    assert len(chunks_db.resource_chunks.distinct("resource_id")) == 1
    worker._sync_search_data(now=102.0)  # no 30 s wait while some are left
    worker._sync_search_data(now=104.0)
    assert len(chunks_db.resource_chunks.distinct("resource_id")) == 3
    lines = [r.getMessage() for r in caplog.records]
    assert lines[:2] == [
        "Search data in progress: 1 resources indexed so far, 2 left",
        "Search data in progress: 2 resources indexed so far, 1 left",
    ]
    assert lines[2].startswith("Search data: 3 resources indexed")
    worker._sync_search_data(now=106.0)  # done: back to every 30 s
    assert len(caplog.records) == 3


def test_worker_cycle_marks_before_it_indexes(chunks_db, worker, monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        worker.assessment_engine, "run_cycle", lambda: calls.append("mark") or _Empty()
    )
    monkeypatch.setattr(worker, "_process_deletions", lambda: calls.append("delete"))
    monkeypatch.setattr(worker, "_sync_search_data", lambda: calls.append("index"))
    worker._cycle()
    assert calls == ["mark", "delete", "index"]


class _Empty:
    swept = mirrored = marked = retried = failed = 0


def test_catalogue_link_requires_exact_url_and_current_topic(chunks_db, encoder):
    title = "Presidential address to the national council of scholars"
    link = "https://example.org/records?id=74"
    resource(chunks_db, 1, "Source link.", type="ARTICLE", title=title,
             canonical_url=link, catalogue_reference=True)
    text = "The council met scholars to discuss education and reform. " + "Details. " * 20
    note = resource(chunks_db, 2, text + f"\n\n## References\n[Record]({link}0)")
    retrieval.sync(encoder)
    assert not retrieval.search(title, topic_id=TOPIC, encoder=encoder).hits
    chunks_db.resources.update_one({"_id": note}, {
        "$set": {"body_markdown": text + f"\n\n## References\n[Record]({link})"},
        "$inc": {"revision": 1},
    })
    retrieval.sync(encoder)
    result = retrieval.search(title, topic_id=TOPIC, encoder=encoder)
    assert result.hits[0].resource_id == str(note)
    assert not retrieval.search(title, topic_id=TOPIC, threshold=0.99, encoder=encoder).hits


def test_exact_reading_title_takes_priority_over_a_similar_note(chunks_db, encoder):
    title = "Who makes the rules?"
    wanted = resource(chunks_db, 1, "The elected council decides by majority vote.", title=title)
    resource(chunks_db, 2, "Who makes the rules in a sports competition?", title="Sport")
    retrieval.sync(encoder)
    hits = retrieval.search(title, topic_id=TOPIC, encoder=encoder).hits
    assert [hit.resource_id for hit in hits] == [str(wanted)]
