"""MongoDB connection. Must stay compatible with MongoDB 6.0 and 8.0."""

from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


@lru_cache
def get_client() -> MongoClient:
    # Lazy: no network I/O happens until the first operation.
    # tz_aware: stored dates come back as aware UTC datetimes.
    return MongoClient(get_settings().mongodb_uri, serverSelectionTimeoutMS=3000, tz_aware=True)


def get_db() -> Database:
    # Database name comes from the URI path (e.g. /css_compass).
    return get_client().get_default_database()
