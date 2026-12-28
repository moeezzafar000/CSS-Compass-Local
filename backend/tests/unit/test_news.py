"""M07 units: category scoring (SRS 5.1.6) and feed parsing. No database, no network."""

import pytest

from app.schemas.news import Category
from app.services import news_categories, news_feed

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title> Budget  cuts &amp; tax </title><link>https://Example.com/a?utm_source=x&amp;id=7#top</link>
<description>&lt;p&gt;Long &lt;b&gt;text&lt;/b&gt;&lt;/p&gt;</description>
<pubDate>Thu, 03 Dec 2026 10:00:00 +0500</pubDate></item>
<item><title></title><link>https://example.com/b</link>
<pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>No date</title><link>https://example.com/c</link></item>
<item><title>Bad link</title><link>javascript:alert(1)</link>
<pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_strong_economy_item_gets_a_category() -> None:
    result = news_categories.score(
        "Central bank holds the policy rate. Inflation slowed and the budget deficit narrowed."
    )
    assert result.category == Category.ECONOMY
    assert result.flag is None and result.score >= 0.5
    assert "policy rate" in result.matched_terms


def test_weak_match_is_held() -> None:
    result = news_categories.score("Local cricket team wins the final")
    assert result.category is None and result.flag == "WEAK"


def test_tie_is_held_as_ambiguous() -> None:
    # 3 weight points each: economy (inflation 2 + tax 1) and environment (monsoon 2 + flood 1)
    result = news_categories.score("Inflation tax monsoon flood")
    assert result.category is None and result.flag == "AMBIGUOUS"


def test_phrases_match_whole_words_only() -> None:
    assert news_categories.score("pakistani lawyers").matched_terms == []


def test_parse_keeps_only_valid_items_and_short_clean_fields() -> None:
    items, rejected = news_feed.parse(RSS)
    assert rejected == 3
    (item,) = items
    assert item.title == "Budget cuts & tax"
    assert item.url == "https://example.com/a?id=7"
    assert item.excerpt == "Long text"
    assert item.published_at.hour == 5  # 10:00 +0500 in UTC


def test_excerpt_is_truncated() -> None:
    text = news_feed.excerpt("word " * 200)
    assert text is not None and len(text) <= 302 and text.endswith("…")


@pytest.mark.parametrize(
    "data",
    [
        b"not xml",
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss></rss>',
        b"<feed></feed>",
    ],
)
def test_bad_feeds_are_refused(data: bytes) -> None:
    with pytest.raises(news_feed.FeedError):
        news_feed.parse(data)


def test_canonical_url_refuses_non_web_links() -> None:
    assert news_feed.canonical_url("ftp://example.com/x") is None
    assert news_feed.canonical_url("https://localhost/x") is None
