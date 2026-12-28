"""Fetch and parse the one allowlisted RSS feed (SRS 5.1.6 steps 01 to 04).

Safe by construction: the URL comes from configuration, never from a request; only http(s) is
fetched; the fetch has a 10 second timeout and a size cap; redirects must stay on https; XML
with a DOCTYPE or entities is refused; only title, a short excerpt, link and date are kept.
"""

import html
import http.client
import queue
import re
import threading
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree

TIMEOUT_SECONDS = 10
MAX_BYTES = 1_000_000
MAX_ITEMS = 100
EXCERPT_CHARS = 300
# Tracking fields: these prefixes, or these exact names. Exact names, not prefixes, so a
# meaningful field such as `refid` or `reference` is kept (SRS 5.1.6 step 03).
_TRACKING_PREFIXES = ("utm_", "mc_")
_TRACKING_KEYS = frozenset({"fbclid", "gclid", "ref", "ref_src", "cmp", "cmpid"})
_TAG = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"\s+")
_NOT_WORD = re.compile(r"[\W_]+")


class FeedError(Exception):
    """The feed could not be fetched or read. The message is safe to show an admin."""


@dataclass(frozen=True)
class FeedItem:
    title: str
    url: str
    excerpt: str | None
    published_at: datetime


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        if urlsplit(newurl).scheme != "https":
            raise FeedError("The feed redirected to a non-HTTPS address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "the-aspirant-feed-import"})
    opener = urllib.request.build_opener(_HttpsOnly)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            data = response.read(MAX_BYTES + 1)
    except FeedError:
        raise
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
        raise FeedError("The feed could not be reached.") from error
    if len(data) > MAX_BYTES:
        raise FeedError("The feed is larger than the 1 MB limit.")
    return data


def fetch(url: str) -> bytes:
    """Download the feed. Tests replace this function; nothing else touches the network.

    The socket timeout bounds each step, not the whole download, and name lookup has no
    timeout at all. So the download runs in its own thread and the import gives up after
    TIMEOUT_SECONDS in total (NFR-11). A thread left behind is a daemon thread.
    """
    if urlsplit(url).scheme != "https":
        raise FeedError("The feed address must start with https://.")
    outcome: queue.Queue[tuple[bool, object]] = queue.Queue(maxsize=1)

    def work() -> None:
        try:
            outcome.put((True, _download(url)))
        except Exception as error:  # handed to the caller below
            outcome.put((False, error))

    threading.Thread(target=work, name="news-feed-fetch", daemon=True).start()
    try:
        ok, value = outcome.get(timeout=TIMEOUT_SECONDS)
    except queue.Empty:
        raise FeedError(f"The feed did not answer within {TIMEOUT_SECONDS} seconds.") from None
    if ok:
        return value  # type: ignore[return-value]
    raise value  # type: ignore[misc]


def clean_text(value: str | None) -> str:
    return _SPACE.sub(" ", html.unescape(_TAG.sub(" ", value or ""))).strip()


def excerpt(value: str | None) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    if len(text) <= EXCERPT_CHARS:
        return text
    return text[:EXCERPT_CHARS].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def normalize_title(title: str) -> str:
    """Case, Unicode compatibility forms, punctuation and spacing do not count.

    Letters of every script are kept, so two different Urdu headlines do not both become ""
    (the old ASCII-only rule did that). A title with no letters or digits normalises to "".
    """
    folded = unicodedata.normalize("NFKC", title).casefold()
    return _SPACE.sub(" ", _NOT_WORD.sub(" ", folded)).strip()


def _is_tracking(key: str) -> bool:
    key = key.lower()
    return key in _TRACKING_KEYS or key.startswith(_TRACKING_PREFIXES)


def canonical_url(url: str) -> str | None:
    """Lower-case host, no fragment, no tracking fields. None if not a public http(s) link."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or "." not in parts.hostname:
        return None
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _is_tracking(k)
    ]
    host = parts.hostname.lower() + (f":{parts.port}" if parts.port else "")
    return urlunsplit((parts.scheme, host, parts.path or "/", urlencode(query), ""))


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError):
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).astimezone(UTC)


def parse(data: bytes) -> tuple[list[FeedItem], int]:
    """Returns (valid items, number of malformed items rejected)."""
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise FeedError("The feed uses unsupported XML.")
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise FeedError("The feed is not valid RSS.") from error
    nodes = root.findall("./channel/item")
    if root.tag != "rss":
        raise FeedError("The feed is not RSS 2.0.")
    items: list[FeedItem] = []
    rejected = 0
    for node in nodes[:MAX_ITEMS]:
        title = clean_text(node.findtext("title"))
        url = canonical_url(node.findtext("link") or "")
        published = _parse_date(node.findtext("pubDate"))
        if not title or url is None or published is None or len(title) > 300:
            rejected += 1
            continue
        items.append(FeedItem(title, url, excerpt(node.findtext("description")), published))
    return items, rejected
