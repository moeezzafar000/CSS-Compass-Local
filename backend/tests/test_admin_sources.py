"""GET /admin/sources: the names behind the source pickers (D38)."""

import pytest
from bson import ObjectId

from app.db import get_db

SOURCES = "/api/v1/admin/sources"


@pytest.fixture(autouse=True)
def _no_sources() -> None:
    get_db().drop_collection("sources")  # not one of the collections conftest resets


def _source(title: str) -> dict:
    return {
        "_id": ObjectId(),
        "title": title,
        "publisher": "CSS Compass AI team",
        "source_kind": "TEAM_AUTHORED",
        "url": None,
    }


def test_lists_every_source_by_title_with_only_names(client, admin) -> None:
    second, first = _source("Zonal notes"), _source("Atlas notes")
    get_db()["sources"].insert_many([second, first])

    response = client.get(SOURCES)

    assert response.status_code == 200
    assert response.json() == [
        {"id": str(doc["_id"]), "title": doc["title"], "publisher": "CSS Compass AI team"}
        for doc in (first, second)
    ]


def test_no_sources_is_an_empty_list(client, admin) -> None:
    assert client.get(SOURCES).json() == []
