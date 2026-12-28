from app.repositories import sources
from app.schemas.sources import SourceName


def list_names() -> list[SourceName]:
    return [
        SourceName(id=str(doc["_id"]), title=doc["title"], publisher=doc["publisher"])
        for doc in sources.find_all()
    ]
