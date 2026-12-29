"""M08 assistant: API-25 POST /assistant/guidance (SRS 4.9.3, UC-08, FR-041 to 045, IT-07)."""

import pytest
from bson import ObjectId

from app.ai.errors import ModelUnavailableError
from app.repositories import resource_chunks
from app.services import assistant, retrieval
from tests.m08_samples import (
    OTHER_TOPIC,
    SUBJECT,
    TOPIC,
    BagOfWordsEncoder,
    resource,
)

URL = "/api/v1/assistant/guidance"
LAHORE = (
    "The Lahore Resolution was adopted in March 1940 at Minto Park. "
    "It demanded independent states for the Muslim majority areas of the north west and east. "
    "The resolution was moved by A. K. Fazlul Huq."
)
CLIMATE = "Glaciers in the north are melting fast. Floods in 2022 displaced millions of people."
QUESTION = "What did the Lahore Resolution of 1940 demand for Muslim majority areas?"


@pytest.fixture
def encoder(monkeypatch) -> BagOfWordsEncoder:
    encoder = BagOfWordsEncoder()
    monkeypatch.setattr(assistant, "get_encoder", lambda: encoder)
    return encoder


@pytest.fixture
def corpus(db, encoder):
    """A subject and topic with one indexed note on the question and one off-topic note."""
    db.drop_collection("resource_chunks")
    resource_chunks.ensure_indexes.cache_clear()
    resource_chunks.ensure_indexes()
    db.subjects.delete_many({})
    db.topics.delete_many({})
    db.subjects.insert_one({"_id": SUBJECT, "code": "PA", "name": "Pakistan Affairs"})
    db.topics.insert_one(
        {"_id": TOPIC, "subject_id": SUBJECT, "code": "PA-01", "name": "Freedom movement"}
    )
    db.topics.insert_one(
        {"_id": OTHER_TOPIC, "subject_id": SUBJECT, "code": "PA-02", "name": "Climate"}
    )
    lahore = resource(db, 1, LAHORE, title="Lahore Resolution note")
    resource(db, 2, CLIMATE, title="Climate note", topic_ids=[OTHER_TOPIC])
    retrieval.sync(encoder)
    return {"lahore": lahore}


def ask(client, headers, **body):
    return client.post(
        URL, json={"topic_id": str(TOPIC), "query": QUESTION, **body}, headers=headers
    )


def test_explain_returns_published_passages_with_citations(private_result, client, signed_in, corpus) -> None:
    response = ask(client, signed_in, mode="EXPLAIN")
    assert response.status_code == 200
    body = private_result(response.json())
    assert body["status"] == "OK" and body["output_label"] == "Retrieved guidance"
    assert body["topic"]["name"] == "Freedom movement"
    assert body["topic"]["subject_name"] == "Pakistan Affairs"
    [passage] = body["passages"]
    assert (
        passage["resource_id"] == str(corpus["lahore"])
        and passage["title"] == "Lahore Resolution note"
    )
    assert LAHORE[passage["start"] : passage["end"]] == passage["excerpt"]
    assert body["citations"] == [
        {k: passage[k] for k in ("resource_id", "title", "revision", "start", "end", "field")}
    ]
    assert body["outline"] is None and body["suggestions"] == []
    assert "1 approved passage" in body["guidance"]


def test_search_stays_in_the_chosen_topic(client, signed_in, corpus) -> None:
    response = ask(client, signed_in, query="glaciers floods melting displaced")
    body = response.json()
    assert body["status"] == "NO_CONTEXT"  # the climate note is in another topic
    assert body["passages"] == [] and body["citations"] == []
    assert "Not enough approved material" in body["guidance"]


def test_no_context_when_nothing_reaches_the_threshold(private_result, client, signed_in, corpus) -> None:
    body = private_result(ask(client, signed_in, query="photosynthesis chlorophyll").json())
    assert body["status"] == "NO_CONTEXT" and body["passages"] == []
    assert body["retrieval"]["threshold"] == retrieval.DEFAULT_THRESHOLD


def test_withdrawn_source_is_never_shown(client, signed_in, corpus, db) -> None:
    db.resources.update_one({"_id": corpus["lahore"]}, {"$set": {"status": "WITHDRAWN"}})
    body = ask(client, signed_in).json()  # its chunks are still in the index (IT-07)
    assert body["status"] == "NO_CONTEXT" and body["citations"] == []


def test_outline_names_its_template_and_copies_cited_points(private_result, client, signed_in, corpus) -> None:
    body = private_result(ask(client, signed_in, mode="OUTLINE").json())
    outline = body["outline"]
    assert outline["template_id"] == "descriptive-answer" and outline["template_version"] == 1
    with_points = [s for s in outline["sections"] if s["points"]]
    assert [s["heading"] for s in with_points] == ["Main points"]
    points = with_points[0]["points"]
    assert 1 <= len(points) <= assistant.POINTS_PER_PASSAGE
    for point in points:
        citation = point["citation"]
        assert citation["resource_id"] == str(corpus["lahore"])
        assert LAHORE[citation["start"] : citation["end"]].strip() == point["text"]
    starts = [p["citation"]["start"] for p in points]
    assert starts == sorted(starts)  # text order
    assert any("independent states" in p["text"] for p in points)  # closest to the question


def test_outline_template_follows_the_subject(private_result, client, signed_in, corpus, db) -> None:
    db.subjects.update_one({"_id": SUBJECT}, {"$set": {"code": "CA"}})
    body = private_result(ask(client, signed_in, mode="OUTLINE").json())
    assert body["outline"]["template_id"] == "current-affairs-issue"


def test_outline_without_context_still_gives_the_template(client, signed_in, corpus) -> None:
    body = ask(client, signed_in, mode="OUTLINE", query="photosynthesis chlorophyll").json()
    assert body["status"] == "NO_CONTEXT"
    assert body["outline"]["sections"] and all(not s["points"] for s in body["outline"]["sections"])


def test_improve_names_rules_and_links_points_not_found(private_result, client, signed_in, corpus) -> None:
    draft = "Pakistan was created in 1947. Jinnah led the Muslim League."
    response = ask(client, signed_in, mode="IMPROVE", draft_text=draft)
    assert response.status_code == 200
    suggestions = private_result(response.json())["suggestions"]
    rules = {s["rule_id"] for s in suggestions}
    assert len(suggestions) == 3 and suggestions[0]["rule_id"] == "retrieval:point-not-found"
    assert {"writing:introduction", "writing:paragraphs"} <= rules
    missing = [s for s in suggestions if s["rule_id"] == "retrieval:point-not-found"]
    assert missing
    assert {m["resource"]["resource_id"] for m in missing} == {str(corpus["lahore"])}
    assert all("mark" not in s["message"].lower() for s in suggestions)


def test_improve_does_not_flag_a_point_the_draft_covers(private_result, client, signed_in, corpus) -> None:
    draft = (
        "The Lahore Resolution was adopted in March 1940 at Minto Park. It demanded independent "
        "states for the Muslim majority areas of the north west and east. The resolution was "
        "moved by A. K. Fazlul Huq."
    )
    suggestions = private_result(ask(client, signed_in, mode="IMPROVE", draft_text=draft).json())["suggestions"]
    assert "retrieval:point-not-found" not in {s["rule_id"] for s in suggestions}


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({"query": "x" * 1001}, "query"),
        ({"query": "   "}, "query"),
        ({"topic_id": "not-an-id"}, "topic_id"),
        ({"mode": "WRITE_MY_ESSAY"}, "mode"),
        ({"mode": "IMPROVE"}, "draft_text"),
        ({"mode": "EXPLAIN", "draft_text": "A draft."}, "draft_text"),
        ({"mode": "IMPROVE", "draft_text": "word " * 601}, "draft_text"),
        ({"extra": 1}, "extra"),
    ],
)
def test_invalid_requests_return_422(client, signed_in, corpus, body, path) -> None:
    response = ask(client, signed_in, **body)
    assert response.status_code == 422
    assert path in {f["path"] for f in response.json()["error"]["fields"]}


def test_query_of_exactly_1000_characters_is_accepted(client, signed_in, corpus) -> None:
    assert ask(client, signed_in, query="a" * 1000).status_code == 200


def test_unknown_topic_returns_422(client, signed_in, corpus) -> None:
    response = ask(client, signed_in, topic_id=str(ObjectId()))
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == [{"path": "topic_id", "issue": "unknown"}]


def test_model_unavailable_returns_503_never_guidance(
    client, signed_in, corpus, monkeypatch
) -> None:
    def broken():
        raise ModelUnavailableError("SEMANTIC_MODEL_ENABLED is off")

    monkeypatch.setattr(assistant, "get_encoder", broken)
    response = ask(client, signed_in)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "MODEL_UNAVAILABLE"


def test_twenty_one_calls_in_an_hour_are_rate_limited(client, signed_in, corpus) -> None:
    for _ in range(assistant.RATE_LIMIT):
        assert ask(client, signed_in, query="photosynthesis").status_code == 200
    response = ask(client, signed_in, query="photosynthesis")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_requires_a_signed_in_student(client, admin, corpus) -> None:
    assert ask(client, admin).status_code == 403
    client.cookies.clear()
    assert client.post(URL, json={"topic_id": str(TOPIC), "query": QUESTION}).status_code == 401


def test_draft_is_never_stored(client, signed_in, corpus, db) -> None:
    draft = "A unique draft sentence about zebras and quokkas."
    ask(client, signed_in, mode="IMPROVE", draft_text=draft)
    for name in db.list_collection_names():
        assert not any("quokkas" in str(doc) for doc in db[name].find())


def test_points_skip_headings_and_list_markers(private_result, client, signed_in, corpus, db, encoder) -> None:
    body = (
        "# Lahore Resolution demand\n\n"
        "- The Lahore Resolution demanded independent states for Muslim majority areas.\n"
        "- Short line here"
    )
    db.resources.update_one(
        {"_id": corpus["lahore"]}, {"$set": {"body_markdown": body, "revision": 2}}
    )
    retrieval.sync(encoder)
    sections = private_result(ask(client, signed_in, mode="OUTLINE").json())["outline"]["sections"]
    points = [p for s in sections for p in s["points"]]
    assert [p["text"] for p in points] == [
        "The Lahore Resolution demanded independent states for Muslim majority areas."
    ]
    citation = points[0]["citation"]
    assert body[citation["start"] : citation["end"]] == points[0]["text"]


def test_explain_uses_the_selected_sentences_source(client, signed_in, corpus):
    public = ask(client, signed_in, mode="EXPLAIN").json()
    assert "independent states" in public["lead"]
    assert public["lead_citation"]["resource_id"] == str(corpus["lahore"])
    assert public["lead"] in public["passages"][0]["excerpt"]
    assert all(point["text"] != public["lead"] for point in public["support"])


def test_numbered_comparison_requires_both_references(client, signed_in, corpus, db, encoder):
    text = "Article 120 sets the duration. Article 151 specifies the procedure."
    resource(db, 3, text, title="Two provisions")
    retrieval.sync(encoder)
    result = ask(client, signed_in, query="Compare Articles 120 and 151.").json()
    assert result["lead"] == "Article 120 sets the duration."
    assert result["support"][0]["text"] == "Article 151 specifies the procedure."
    missing = ask(client, signed_in, query="Compare Article 120 and Article 152.").json()
    assert missing["status"] == "NO_CONTEXT" and not missing["citations"]


def test_how_to_title_requires_indexed_evidence(client, signed_in, corpus, db, encoder):
    text = "# Writing a summary guide\n\nRead the entire passage carefully. Identify the main idea first. " + "Details and examples. " * 26
    note = resource(db, 3, text, title="Writing a summary guide for students")
    retrieval.sync(encoder)
    answer = ask(client, signed_in, query="Writing a summary guide?").json()
    assert answer["lead_citation"]["resource_id"] == str(note)
    assert answer["lead"] in text
    db.resources.update_one({"_id": note}, {"$inc": {"revision": 1}})
    assert ask(client, signed_in, query="Writing a summary guide?").json()["status"] == "NO_CONTEXT"


def test_follow_up_scoped_to_current_published_source(client, signed_in, corpus, db, encoder):
    # Keep lexical overlap in the synthetic encoder. Real paraphrases run with MiniLM.
    db.resources.update_one({"_id": corpus["lahore"]}, {"$set": {
        "body_markdown": "The Lahore Resolution was significant because it changed policy.",
        "revision": 2,
    }})
    retrieval.sync(encoder)
    body = dict(query="Why was it significant?", context_resource_id=str(corpus["lahore"]))
    result = ask(client, signed_in, **body).json()
    assert result["lead_citation"]["resource_id"] == body["context_resource_id"]
    assert ask(client, signed_in, **dict(body, query="How do I bake a cake?")).json()["status"] == "NO_CONTEXT"
    db.resources.update_one({"_id": corpus["lahore"]}, {"$set": {"topic_ids": [OTHER_TOPIC]}})
    assert not ask(client, signed_in, **body).json()["citations"]


def test_catalogue_title_resolves_to_the_dated_paragraph_only(
    client, signed_in, corpus, db, encoder
) -> None:
    title = "Address of the Chancellor to the Council, 11 August 1947"
    address = "https://example.org/records?id=74"
    catalogue = resource(db, 4, "Primary source.", type="ARTICLE", title=title,
                         canonical_url=address, catalogue_reference=True)
    statement = "On 11 August 1947 Taylor spoke to the council about citizenship."
    body = (statement + " He described how citizens could participate in government.\n\n"
            "On 12 August 1948 the council discussed another policy.\n\n"
            f"## References\n\n- [Transcript]({address})")
    note = resource(db, 5, body, title="Citizenship and participation")
    retrieval.sync(encoder)
    for question in (title, "What did the Chancellor say on August 11, 1947?"):
        data = ask(client, signed_in, query=question).json()
        assert data["status"] == "OK" and data["lead"] == statement
        assert data["reading"] == {"resource_id": str(catalogue), "title": title}
        assert data["lead_citation"]["resource_id"] == str(note)
        assert data["support"][0]["text"].startswith("He described")
        assert "1948" not in str(data["support"])
        assert "References" not in data["passages"][0]["excerpt"]
    wrong = ask(client, signed_in, query=title.replace("1947", "1957")).json()
    assert wrong["status"] == "NO_CONTEXT" and "reading" not in wrong
    other = ask(client, signed_in, query=title, topic_id=str(OTHER_TOPIC)).json()
    assert other["status"] == "NO_CONTEXT" and "reading" not in other
    db.resources.update_one({"_id": note}, {"$inc": {"revision": 1}})
    stale = ask(client, signed_in, query=title).json()
    assert stale["status"] == "NO_CONTEXT" and stale["citations"] == []
    assert stale["reading"]["resource_id"] == str(catalogue)
    db.resources.update_one({"_id": catalogue}, {"$set": {"status": "WITHDRAWN"}})
    assert "reading" not in ask(client, signed_in, query=title).json()


def test_readings_list_uses_only_live_indexed_titles(client, signed_in, corpus, db):
    url = f"/api/v1/assistant/readings?topic_id={TOPIC}"
    resource(db, 7, "Link only", type="ARTICLE", catalogue_reference=True)
    assert client.get(url, headers=signed_in).json() == [
        {"resource_id": str(corpus["lahore"]), "title": "Lahore Resolution note"}
    ]
    db.resources.update_one({"_id": corpus["lahore"]}, {"$inc": {"revision": 1}})
    assert client.get(url, headers=signed_in).json() == []
