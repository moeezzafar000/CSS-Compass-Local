"""M13: what counts as a lecture link. Only YouTube watch links are accepted.

Lectures are links, never files: nothing here (or anywhere in M13) downloads, copies or
re-hosts a video. The student's browser loads the player straight from YouTube.
"""

import re
from urllib.parse import parse_qs, urlsplit

_WATCH_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }
)
_SHORT_HOSTS = frozenset({"youtu.be", "www.youtu.be"})
_PATH_PREFIXES = frozenset({"embed", "shorts", "live"})
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def _candidate(host: str, path: str, query: str) -> str | None:
    segments = [part for part in path.split("/") if part]
    if host in _SHORT_HOSTS:
        return segments[0] if len(segments) == 1 else None
    if host not in _WATCH_HOSTS:
        return None
    if path == "/watch":
        values = parse_qs(query).get("v", [])
        return values[0] if len(values) == 1 else None
    if len(segments) == 2 and segments[0] in _PATH_PREFIXES:
        return segments[1]
    return None


def video_id(url: str) -> str | None:
    """The 11-character YouTube video id in `url`, or None if it is not a YouTube video link.

    Accepts https links only, on the standard port, with no credentials. Channel, playlist
    and search pages have no video id, so they are not lecture links.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port not in (None, 443):
        return None
    candidate = _candidate((parts.hostname or "").lower(), parts.path, parts.query)
    return candidate if candidate and _VIDEO_ID.fullmatch(candidate) else None
