"""M07 duplicate checks (FR-036, FR-037, A1.20): offline RSS fixtures only, no network.

The fixtures in data/fixtures/news_feed_synthetic_day*.xml are invented items on a reserved
.test domain. Nothing here opens a socket: `fetch` reads a fixture or a stand-in download.
"""

import http.client
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from bson import ObjectId

from app.config import get_settings
from app.db.indexes import INDEXES
from app.repositories import articles, feed_jobs
from app.services import news_feed

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"
DAY1 = (FIXTURES / "news_feed_synthetic_day1.xml").read_bytes()
DAY2 = (FIXTURES / "news_feed_synthetic_day2.xml").read_bytes()
ADMIN = "/api/v1/admin/current-affairs"
RATE = "https://wire.example.test/economy/rate-hold"
OTHER_RATE = "https://other-outlet.example.test/markets/rate-decision"


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for repository in (articles, feed_jobs):
        db.drop_collection(repository.__name__.rsplit(".", 1)[-1])
        repository.ensure_indexes.cache_clear()
        repository.ensure_indexes()


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("NEWS_FEED_URL", "https://wire.example.test/rss")
    monkeypatch.setenv("NEWS_FEED_NAME", "Synthetic Wire")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture
def feed(configured, monkeypatch):
    state = {"data": DAY1}
    monkeypatch.setattr(news_feed, "fetch", lambda url: state["data"])
    return state


def run(client, admin) -> dict:
    job_id = client.post(f"{ADMIN}/sync", json={}, headers=admin).json()["job_id"]
    return client.get(f"/api/v1/admin/jobs/{job_id}").json()


def counts(job: dict) -> dict:
    return {k: job[k] for k in ("fetched", "kept", "duplicates", "rejected", "held")}


def by_url(db) -> dict[str, dict]:
    return {a["canonical_url"]: a for a in db.articles.find()}


# ---- repeat imports ---------------------------------------------------------------------


def test_first_import_keeps_valid_items_and_rejects_malformed_ones(client, admin, feed, db):
    job = run(client, admin)
    assert job["state"] == "DONE"
    assert counts(job)["fetched"] == 10 and job["kept"] == 6 and job["rejected"] == 4
    stored = by_url(db)
    # Distinct articles told apart only by a meaningful query field stay distinct.
    assert "https://wire.example.test/story?refid=101" in stored
    assert "https://wire.example.test/story?refid=102" in stored
    # Tracking fields are dropped from the stored link.
    assert "https://wire.example.test/climate/floods" in stored
    # Two different Urdu headlines are not "the same title" (they used to both normalise to "").
    urdu = [a for a in stored.values() if "/ur/" in a["canonical_url"]]
    assert len(urdu) == 2 and len({a["title_norm"] for a in urdu}) == 2
    assert all(a["same_title_as"] is None for a in stored.values())
    assert {a["review_flag"] for a in urdu} != {"DUPLICATE_TITLE"}


def test_importing_the_same_feed_twice_adds_nothing(client, admin, feed, db):
    run(client, admin)
    before = {a["_id"]: a["canonical_url"] for a in db.articles.find()}
    job = run(client, admin)
    assert job["state"] == "DONE" and job["kept"] == 0 and job["duplicates"] == 6
    assert {a["_id"]: a["canonical_url"] for a in db.articles.find()} == before


def test_next_day_variants_are_one_entry_and_a_shared_headline_is_kept_and_noted(
    client, admin, feed, db
):
    run(client, admin)
    first = by_url(db)[RATE]
    feed["data"] = DAY2
    job = run(client, admin)
    # Rate hold (utm, fbclid, case, fragment), floods (ref) and refid=101 are repeats.
    assert counts(job) == {"fetched": 5, "kept": 2, "duplicates": 3, "rejected": 0, "held": 1}
    stored = by_url(db)
    assert len(stored) == 8
    other = stored[OTHER_RATE]
    # Same normalised headline, another link: stored as its own entry, never merged.
    assert other["title_norm"] == first["title_norm"]
    assert other["same_title_as"] == first["_id"]
    assert other["review_flag"] == "DUPLICATE_TITLE"
    assert stored["https://wire.example.test/climate/glacier-survey"]["same_title_as"] is None

    rows = {i["source_url"]: i for i in client.get(ADMIN, headers=admin).json()["items"]}
    assert rows[OTHER_RATE]["same_title_as"] == {
        "id": str(first["_id"]),
        "title": "Central bank holds the policy rate",
        "source_name": "Synthetic Wire",
        "status": "DRAFT",
    }
    assert rows[RATE]["same_title_as"] is None


# ---- distinct publishers ----------------------------------------------------------------


def manual(**fields) -> dict:
    return {
        "title": "Central Bank holds the policy rate",
        "summary": "The policy rate was left unchanged, an invented outlet reported.",
        "source_name": "Another Synthetic Outlet",
        "source_url": "https://another.example.test/rate",
        "published_at": "2026-12-07T00:00:00Z",
        "categories": ["ECONOMY"],
        **fields,
    }


def test_another_publisher_with_the_same_headline_is_a_separate_entry(client, admin, feed, db):
    run(client, admin)
    first = by_url(db)[RATE]
    created = client.post(ADMIN, json=manual(), headers=admin)
    assert created.status_code == 201
    entry = db.articles.find_one({"_id": ObjectId(created.json()["id"])})
    assert entry["source_name"] == "Another Synthetic Outlet"
    assert entry["same_title_as"] == first["_id"] and entry["review_flag"] is None
    # Both can be published; students see two attributed items, not one merged item.
    for article_id in (str(first["_id"]), created.json()["id"]):
        url = f"{ADMIN}/{article_id}"
        current = db.articles.find_one({"_id": ObjectId(article_id)})
        if not current["categories"]:
            body = {"expected_revision": current["revision"], "categories": ["ECONOMY"]}
            assert client.patch(url, json=body, headers=admin).status_code == 200
        revision = db.articles.find_one({"_id": ObjectId(article_id)})["revision"]
        for step, rev in (("SUBMIT", revision), ("APPROVE", revision + 1)):
            review = f"/api/v1/admin/content/article/{article_id}/review"
            body = {"decision": step, "expected_revision": rev}
            assert client.post(review, json=body, headers=admin).status_code == 200
    cards = client.get("/api/v1/current-affairs", params={"category": "ECONOMY"}).json()
    assert {c["source_name"] for c in cards["items"]} == {
        "Synthetic Wire",
        "Another Synthetic Outlet",
    }


def test_the_same_link_from_another_name_is_still_one_entry(client, admin, feed, db):
    run(client, admin)
    variant = "https://WIRE.example.test/economy/rate-hold?utm_source=x#x"
    response = client.post(ADMIN, json=manual(source_url=variant), headers=admin)
    assert response.status_code == 409
    assert db.articles.count_documents({"canonical_url": RATE}) == 1


def test_a_weak_match_with_a_shared_headline_still_records_the_shared_headline(
    client, admin, feed, db
):
    run(client, admin)
    first = by_url(db)["https://wire.example.test/ur/1"]
    feed["data"] = DAY1.replace(
        b"https://wire.example.test/ur/1", b"https://wire.example.test/ur/9"
    )
    run(client, admin)
    again = by_url(db)["https://wire.example.test/ur/9"]
    assert again["review_flag"] == "WEAK"  # the category reason is kept
    assert again["same_title_as"] == first["_id"]  # and the shared headline is not lost


def test_correcting_a_headline_checks_it_again(client, admin, feed, db):
    run(client, admin)
    first = by_url(db)[RATE]
    created = client.post(ADMIN, json=manual(title="Rates unchanged"), headers=admin).json()
    url = f"{ADMIN}/{created['id']}"
    body = {"expected_revision": 1, "title": "Central bank holds the policy rate."}
    assert client.patch(url, json=body, headers=admin).status_code == 200
    stored = db.articles.find_one({"_id": ObjectId(created["id"])})
    assert stored["title_norm"] == first["title_norm"] and stored["same_title_as"] == first["_id"]
    body = {"expected_revision": 2, "title": "Rates left alone again"}
    assert client.patch(url, json=body, headers=admin).status_code == 200
    stored = db.articles.find_one({"_id": ObjectId(created["id"])})
    assert stored["title_norm"] == "rates left alone again" and stored["same_title_as"] is None


def test_headlines_without_letters_or_digits_match_nothing(client, admin, feed, db):
    item = "<item><title>{t}</title><link>https://wire.example.test/{s}</link><pubDate>{d}</pubDate></item>"
    date = "Mon, 07 Dec 2026 09:00:00 GMT"
    body = item.format(t="…", s="x", d=date) + item.format(t="— · —", s="y", d=date)
    feed["data"] = f'<rss version="2.0"><channel>{body}</channel></rss>'.encode()
    assert run(client, admin)["kept"] == 2
    assert all(a["same_title_as"] is None for a in db.articles.find())


def test_items_stored_before_this_change_still_list(client, admin, db):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    old = {  # the shape PR 41 and earlier stored: no same_title_as, ASCII-only title_norm
        "canonical_url": "https://old.example.test/a",
        "title": "Old item",
        "title_norm": "old item",
        "permitted_excerpt": "An older stored excerpt.",
        "admin_summary": None,
        "summary_author_id": None,
        "topic_ids": [],
        "categories": [],
        "relevance_score": 0.0,
        "matched_terms": [],
        "dictionary_version": "1",
        "review_flag": "DUPLICATE_TITLE",
        "origin": "RSS",
        "source_id": ObjectId(),
        "source_name": "Old outlet",
        "published_at": now,
        "fetched_at": now,
        "status": "DRAFT",
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }
    db.articles.insert_one(old)
    rows = client.get(ADMIN, headers=admin).json()["items"]
    assert rows[0]["review_flag"] == "DUPLICATE_TITLE" and rows[0]["same_title_as"] is None


def test_title_norm_is_indexed(db):
    assert ("articles", (("title_norm", 1),)) in {(i.collection, tuple(i.keys)) for i in INDEXES}
    keys = [tuple(v["key"]) for v in db.articles.index_information().values()]
    assert (("title_norm", 1),) in keys


# ---- canonical links and headlines --------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://A.Example.TEST/x?utm_source=s&id=4#frag", "https://a.example.test/x?id=4"),
        ("https://a.example.test/x?fbclid=1&gclid=2&ref=home", "https://a.example.test/x"),
        ("https://a.example.test/x?mc_cid=1&ref_src=t&cmpid=9", "https://a.example.test/x"),
        ("https://a.example.test/x?refid=7", "https://a.example.test/x?refid=7"),
        ("https://a.example.test/x?reference=7", "https://a.example.test/x?reference=7"),
        ("https://a.example.test/x?compare=1", "https://a.example.test/x?compare=1"),
        ("https://user:secret@a.example.test/x", "https://a.example.test/x"),
        ("https://a.example.test", "https://a.example.test/"),
        ("ftp://a.example.test/x", None),
        ("https://localhost/x", None),
        ("/relative/link", None),
    ],
)
def test_canonical_url(raw, expected):
    assert news_feed.canonical_url(raw) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Central bank holds the POLICY-RATE!", "central bank holds the policy rate"),
        ("  Floods,   hit\tthe basin ", "floods hit the basin"),
        ("Ｆｕｌｌ ｗｉｄｔｈ", "full width"),
        ("سینیٹ نے پانی کا معاہدہ", "سینیٹ نے پانی کا معاہدہ"),
        ("Café opens", "café opens"),
        ("snake_case_title", "snake case title"),
        ("— · …", ""),
    ],
)
def test_normalize_title(title, expected):
    assert news_feed.normalize_title(title) == expected


# ---- invalid input and timeouts ---------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "The feed is not valid RSS."),
        (b"<rss version='2.0'><channel>", "The feed is not valid RSS."),
        (b"<feed xmlns='http://www.w3.org/2005/Atom'/>", "The feed is not RSS 2.0."),
        (b"<?xml version='1.0'?><!DOCTYPE rss><rss/>", "The feed uses unsupported XML."),
        (b"<rss><!ENTITY x 'y'></rss>", "The feed uses unsupported XML."),
        (b"\xff\xfe not xml", "The feed is not valid RSS."),
    ],
)
def test_invalid_feeds_fail_with_a_clear_message(data, message):
    with pytest.raises(news_feed.FeedError, match=message):
        news_feed.parse(data)


def test_an_invalid_feed_fails_the_job_and_keeps_stored_items(client, admin, feed, db):
    run(client, admin)
    before = db.articles.count_documents({})
    feed["data"] = b"<rss version='2.0'><channel><item>"
    job = run(client, admin)
    assert job["state"] == "FAILED" and job["last_error"] == "The feed is not valid RSS."
    assert job["kept"] == 0 and db.articles.count_documents({}) == before
    assert job["last_success_at"] is not None


def test_a_slow_feed_times_out_in_total(configured, monkeypatch):
    monkeypatch.setattr(news_feed, "TIMEOUT_SECONDS", 0.2)

    def stalls(url: str) -> bytes:
        time.sleep(1.5)
        return DAY1

    monkeypatch.setattr(news_feed, "_download", stalls)
    started = time.monotonic()
    with pytest.raises(news_feed.FeedError, match="did not answer within 0.2 seconds"):
        news_feed.fetch("https://wire.example.test/rss")
    assert time.monotonic() - started < 1.0


def test_a_timed_out_import_is_a_failed_job(client, admin, configured, db, monkeypatch):
    monkeypatch.setattr(news_feed, "TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(news_feed, "_download", lambda url: time.sleep(1.5) or DAY1)
    job = run(client, admin)
    assert job["state"] == "FAILED"
    assert job["last_error"] == "The feed did not answer within 0.2 seconds."
    assert db.articles.count_documents({}) == 0 and job["last_success_at"] is None


def test_fetch_returns_the_download_and_passes_its_errors_on(monkeypatch):
    monkeypatch.setattr(news_feed, "_download", lambda url: b"<rss/>")
    assert news_feed.fetch("https://wire.example.test/rss") == b"<rss/>"

    def refuses(url: str) -> bytes:
        raise news_feed.FeedError("The feed could not be reached.")

    monkeypatch.setattr(news_feed, "_download", refuses)
    with pytest.raises(news_feed.FeedError, match="could not be reached"):
        news_feed.fetch("https://wire.example.test/rss")
    with pytest.raises(news_feed.FeedError, match="must start with https"):
        news_feed.fetch("http://wire.example.test/rss")


class _Response:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int) -> bytes:
        return self.data[:size]


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        TimeoutError(),
        http.client.RemoteDisconnected("closed"),
        http.client.BadStatusLine("garbage"),
        http.client.IncompleteRead(b""),
        ConnectionResetError(),
    ],
)
def test_network_errors_become_a_feed_error(monkeypatch, error):
    class Opener:
        def open(self, request, timeout):  # noqa: ANN001, ANN202
            assert timeout == news_feed.TIMEOUT_SECONDS
            raise error

    monkeypatch.setattr(news_feed.urllib.request, "build_opener", lambda *h: Opener())
    with pytest.raises(news_feed.FeedError, match="could not be reached"):
        news_feed._download("https://wire.example.test/rss")


def test_an_oversized_download_is_refused(monkeypatch):
    class Opener:
        def open(self, request, timeout):  # noqa: ANN001, ANN202
            return _Response(b"x" * (news_feed.MAX_BYTES + 5))

    monkeypatch.setattr(news_feed.urllib.request, "build_opener", lambda *h: Opener())
    with pytest.raises(news_feed.FeedError, match="1 MB"):
        news_feed._download("https://wire.example.test/rss")
