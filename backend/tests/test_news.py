"""M07: API-23 list, API-33 import, API-34 status, manual entry and review. Synthetic data."""

import pytest
from bson import ObjectId

from app.ai.news_classifier import Prediction
from app.config import get_settings
from app.repositories import articles, feed_jobs
from app.schemas.news import SyncRequest
from app.services import news_feed, news_import, news_sorting

LIST = "/api/v1/current-affairs"
ADMIN = "/api/v1/admin/current-affairs"
FEED_URL = "https://feed.example.test/rss"

ITEMS = [
    ("Central bank holds the policy rate", "Inflation eased and the budget deficit narrowed.", "a"),
    (
        "Floods hit the Indus basin",
        "Monsoon flood warnings and glacier melt in the climate report.",
        "b",
    ),
    ("Local cricket final", "The home side won.", "c"),
]


def rss(items=ITEMS) -> bytes:
    body = "".join(
        f"<item><title>{t}</title><link>https://news.example.test/{slug}</link>"
        f"<description>{d}</description><pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate></item>"
        for t, d, slug in items
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{body}</channel></rss>'.encode()


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for repository in (articles, feed_jobs):
        db.drop_collection(repository.__name__.rsplit(".", 1)[-1])
        repository.ensure_indexes.cache_clear()
        repository.ensure_indexes()


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setenv("NEWS_FEED_URL", FEED_URL)
    monkeypatch.setenv("NEWS_FEED_NAME", "Sample outlet")
    get_settings.cache_clear()
    state = {"data": rss()}
    monkeypatch.setattr(news_feed, "fetch", lambda url: state["data"])
    yield state
    monkeypatch.undo()
    get_settings.cache_clear()


def manual(**fields) -> dict:
    return {
        "title": "Talks resume on river data",
        "summary": "Officials met to discuss how flow data is shared.",
        "source_name": "Sample outlet",
        "source_url": "https://news.example.test/talks",
        "published_at": "2026-12-03T00:00:00Z",
        "categories": ["PAKISTAN"],
        **fields,
    }


def sync(client, admin, body=None):
    return client.post(f"{ADMIN}/sync", json=body or {}, headers=admin)


def publish(client, admin, article_id: str, revision: int = 1) -> None:
    for step, rev in (("SUBMIT", revision), ("APPROVE", revision + 1)):
        body = {"decision": step, "expected_revision": rev}
        url = f"/api/v1/admin/content/article/{article_id}/review"
        assert client.post(url, json=body, headers=admin).status_code == 200


# ---- access -------------------------------------------------------------------------------


def test_student_list_needs_a_session(client) -> None:
    assert client.get(LIST).status_code == 401


@pytest.mark.parametrize("path", ["", "/source", "/sync"])
def test_admin_routes_refuse_students(client, signed_in, path) -> None:
    if path == "/sync":
        assert client.post(f"{ADMIN}{path}", json={}, headers=signed_in).status_code == 403
    else:
        assert client.get(f"{ADMIN}{path}").status_code == 403
    assert client.get("/api/v1/admin/jobs/" + "a" * 24).status_code == 403


# ---- import (API-33, API-34) ---------------------------------------------------------------


def test_import_without_a_feed_is_503(client, admin) -> None:
    response = sync(client, admin)
    assert response.status_code == 503
    assert client.get(f"{ADMIN}/source").json()["configured"] is False


def test_import_stores_drafts_with_categories_and_holds(client, admin, feed, db) -> None:
    response = sync(client, admin)
    assert response.status_code == 202
    assert response.json()["state"] == "QUEUED"
    job = client.get(f"/api/v1/admin/jobs/{response.json()['job_id']}").json()
    assert job["state"] == "DONE" and job["updated_at"]
    assert {k: job[k] for k in ("fetched", "kept", "duplicates", "rejected", "held")} == {
        "fetched": 3,
        "kept": 3,
        "duplicates": 0,
        "rejected": 0,
        "held": 1,
    }
    assert job["last_success_at"] is not None

    stored = {a["canonical_url"].rsplit("/", 1)[1]: a for a in db.articles.find()}
    assert {a["status"] for a in stored.values()} == {"DRAFT"}
    assert stored["a"]["categories"] == ["ECONOMY"] and stored["a"]["review_flag"] is None
    assert stored["a"]["matched_terms"] and stored["a"]["dictionary_version"]
    assert stored["c"]["categories"] == [] and stored["c"]["review_flag"] == "WEAK"
    assert set(stored["a"]).isdisjoint({"body", "content", "full_text"})


def test_import_uses_the_classifier_when_it_is_on(client, admin, feed, db, monkeypatch) -> None:
    class Fake:
        version, limit, knows_pakistan = "news-test-1", 0.9, True
        calls = 0

        def predict(self, texts):
            Fake.calls += 1
            answers = {"Central": ("ECONOMY", 0.95), "Floods": ("ENVIRONMENT", 0.6)}
            return [Prediction(*answers.get(t.split()[0], ("NOT_RELEVANT", 0.97))) for t in texts]

    monkeypatch.setattr(news_sorting, "get_classifier", Fake)
    job_id = sync(client, admin).json()["job_id"]
    assert client.get(f"/api/v1/admin/jobs/{job_id}").json()["held"] == 2
    assert Fake.calls == 1  # one batch per import
    rows = {a["title"].split()[0]: a for a in client.get(ADMIN).json()["items"]}
    assert rows["Central"]["categories"] == ["ECONOMY"]
    assert rows["Central"]["review_flag"] is None and rows["Central"]["matched_terms"]
    assert rows["Floods"]["categories"] == []
    assert rows["Floods"]["review_flag"] == "LOW_CONFIDENCE"
    assert rows["Local"]["review_flag"] == "NOT_RELEVANT"
    assert rows["Local"]["classifier"] == {
        "version": "news-test-1",
        "label": "NOT_RELEVANT",
        "confidence": 0.97,
    }
    assert {a["status"] for a in db.articles.find()} == {"DRAFT"}  # nothing reaches students
    assert client.get(LIST).json()["total"] == 0


def test_import_without_the_classifier_uses_the_keyword_rules(client, admin, feed, db) -> None:
    sync(client, admin)
    assert all(a["classifier"] is None for a in db.articles.find())


def test_repeating_an_import_stores_each_url_once(client, admin, feed, db) -> None:
    sync(client, admin)
    job_id = sync(client, admin).json()["job_id"]
    job = client.get(f"/api/v1/admin/jobs/{job_id}").json()
    assert job["kept"] == 0 and job["duplicates"] == 3
    assert db.articles.count_documents({}) == 3


def test_same_headline_from_another_link_is_flagged(client, admin, feed, db) -> None:
    sync(client, admin)
    feed["data"] = rss([(ITEMS[0][0], ITEMS[0][1], "other")])
    sync(client, admin)
    flagged = db.articles.find_one({"canonical_url": "https://news.example.test/other"})
    assert flagged["review_flag"] == "DUPLICATE_TITLE"


def test_feed_failure_keeps_published_items(client, admin, feed, db, monkeypatch) -> None:
    sync(client, admin)
    first = db.articles.find_one({"canonical_url": "https://news.example.test/a"})
    publish(client, admin, str(first["_id"]))

    def broken(url):
        raise news_feed.FeedError("The feed could not be reached.")

    monkeypatch.setattr(news_feed, "fetch", broken)
    job_id = sync(client, admin).json()["job_id"]
    job = client.get(f"/api/v1/admin/jobs/{job_id}").json()
    assert job["state"] == "FAILED" and job["last_error"] == "The feed could not be reached."
    assert job["last_success_at"] is not None
    assert db.articles.find_one({"_id": first["_id"]})["status"] == "PUBLISHED"
    source = client.get(f"{ADMIN}/source").json()
    assert source["configured"] and source["last_success_at"]


def test_malformed_feed_fails_the_job_cleanly(client, admin, feed) -> None:
    feed["data"] = b"<html>nope</html>"
    job_id = sync(client, admin).json()["job_id"]
    job = client.get(f"/api/v1/admin/jobs/{job_id}").json()
    assert job["state"] == "FAILED" and job["last_error"] == "The feed is not RSS 2.0."


def test_second_import_while_one_runs_is_409(client, admin, feed, db) -> None:
    news_import.queue(SyncRequest())
    response = sync(client, admin)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "JOB_ALREADY_RUNNING"


def test_unknown_source_id_is_404_and_bad_job_id_is_404(client, admin, feed) -> None:
    assert sync(client, admin, {"source_id": "f" * 24}).status_code == 404
    assert client.get("/api/v1/admin/jobs/" + "f" * 24).status_code == 404
    assert client.get("/api/v1/admin/jobs/not-an-id").status_code == 404


# ---- manual entry, edit, review, student list ---------------------------------------------


def test_manual_entry_then_publish_then_students_see_it(client, admin, db) -> None:
    created = client.post(ADMIN, json=manual(), headers=admin)
    assert created.status_code == 201
    article_id = created.json()["id"]
    assert client.get(LIST).json()["total"] == 0  # a draft is invisible

    publish(client, admin, article_id)
    body = client.get(LIST).json()
    assert body["total"] == 1
    card = body["items"][0]
    assert card["text_kind"] == "SUMMARY" and card["categories"] == ["PAKISTAN"]
    assert card["source_url"] == "https://news.example.test/talks" and card["reviewed_at"]
    assert db.articles.find_one()["origin"] == "MANUAL"


def test_manual_duplicate_is_409(client, admin) -> None:
    assert client.post(ADMIN, json=manual(), headers=admin).status_code == 201
    assert client.post(ADMIN, json=manual(), headers=admin).status_code == 409


@pytest.mark.parametrize(
    "change",
    [{"source_url": "javascript:alert(1)"}, {"summary": "short"}, {"categories": ["SPORT"]}],
)
def test_manual_validation(client, admin, change) -> None:
    assert client.post(ADMIN, json=manual(**change), headers=admin).status_code == 422


def test_imported_excerpt_shows_as_excerpt(client, admin, feed, db) -> None:
    sync(client, admin)
    article = db.articles.find_one({"canonical_url": "https://news.example.test/a"})
    publish(client, admin, str(article["_id"]))
    card = client.get(LIST).json()["items"][0]
    assert card["text_kind"] == "EXCERPT" and card["source_name"] == "Sample outlet"


def test_cannot_publish_without_a_category(client, admin, feed, db) -> None:
    sync(client, admin)
    held = db.articles.find_one({"review_flag": "WEAK"})
    body = {"decision": "SUBMIT", "expected_revision": 1}
    response = client.post(
        f"/api/v1/admin/content/article/{held['_id']}/review", json=body, headers=admin
    )
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == [{"path": "categories", "issue": "required"}]


def test_admin_corrects_the_category_then_publishes(client, admin, feed, db) -> None:
    sync(client, admin)
    held = db.articles.find_one({"review_flag": "WEAK"})
    patch = {"expected_revision": 1, "categories": ["PAKISTAN"]}
    response = client.patch(f"{ADMIN}/{held['_id']}", json=patch, headers=admin)
    assert response.json() == {"id": str(held["_id"]), "status": "DRAFT", "revision": 2}
    assert db.articles.find_one({"_id": held["_id"]})["review_flag"] is None
    publish(client, admin, str(held["_id"]), revision=2)
    assert client.get(LIST, params={"category": "PAKISTAN"}).json()["total"] == 1
    assert client.get(LIST, params={"category": "ECONOMY"}).json()["total"] == 0


def test_edit_errors(client, admin) -> None:
    article_id = client.post(ADMIN, json=manual(), headers=admin).json()["id"]
    url = f"{ADMIN}/{article_id}"
    assert client.patch(url, json={"expected_revision": 1}, headers=admin).status_code == 422
    stale = {"expected_revision": 5, "summary": "A better summary for this."}
    assert client.patch(url, json=stale, headers=admin).status_code == 409
    missing = f"{ADMIN}/{ObjectId()}"
    assert (
        client.patch(missing, json=stale | {"expected_revision": 1}, headers=admin).status_code
        == 404
    )
    publish(client, admin, article_id)
    ok = {"expected_revision": 3, "summary": "A better summary for this."}
    assert client.patch(url, json=ok, headers=admin).status_code == 409  # published: withdraw first


def test_withdrawn_items_disappear(client, admin) -> None:
    article_id = client.post(ADMIN, json=manual(), headers=admin).json()["id"]
    publish(client, admin, article_id)
    body = {"decision": "WITHDRAW", "expected_revision": 3, "reason": "Wrong source"}
    url = f"/api/v1/admin/content/article/{article_id}/review"
    assert client.post(url, json=body, headers=admin).status_code == 200
    assert client.get(LIST).json()["total"] == 0


def test_admin_list_filters_and_paging(client, admin, feed) -> None:
    sync(client, admin)
    everything = client.get(ADMIN).json()
    assert everything["total"] == 3
    held = next(i for i in everything["items"] if i["review_flag"] == "WEAK")
    assert held["status"] == "DRAFT" and held["origin"] == "RSS"
    assert client.get(ADMIN, params={"status": "PUBLISHED"}).json()["total"] == 0
    assert client.get(ADMIN, params={"category": "ECONOMY"}).json()["total"] == 1
    assert client.get(ADMIN, params={"page_size": 2}).json()["items"].__len__() == 2
    assert client.get(ADMIN, params={"category": "NOPE"}).status_code == 422


def test_list_rejects_unknown_parameters(client, signed_in) -> None:
    assert client.get(LIST, params={"category": "NOPE"}).status_code == 422
    assert client.get(LIST, params={"x": "1"}).status_code == 422
    assert client.get(LIST, params={"page_size": 51}).status_code == 422
