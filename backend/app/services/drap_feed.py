"""DRAP's official product-recall RSS feed, read with feedparser.

What we found (4 Dec 2026): dra.gov.pk has no documented API. It publishes an RSS 2.0 feed for the
"Product Recalls" category; robots.txt only disallows /wp-admin/. The feed has titles, links and dates,
but no batch numbers, so it is one of the *discovery* sources (see drap_discovery.py). Batch numbers come from
the alert pages and PDFs, and only reach the matching database after a person approves them.

Network access for the feed stays in fetch_feed (one small request, timeout and size limit).
"""
import re
from dataclasses import dataclass
from datetime import date

import feedparser
import httpx

FEED_URL = "https://www.dra.gov.pk/category/safety_info/product_recalls/feed/"
TIMEOUT_S = 15
MAX_BYTES = 2 * 1024 * 1024
USER_AGENT = "DawaCheckRx/1.0 (checks for new DRAP recall notices; a few requests per user action)"
_ALERT_NO = re.compile(r"^\s*(\d{1,4})\s*[.):\-]")


class FeedError(Exception):
    pass


@dataclass(frozen=True)
class FeedItem:
    alert_no: str | None
    title: str
    link: str
    published: str | None
    published_on: date | None = None


def parse_feed(xml_bytes: bytes) -> list[FeedItem]:
    """Pure: RSS 2.0 bytes -> items. Raises FeedError if it is not an RSS feed."""
    if b"<!DOCTYPE" in xml_bytes[:2048] or b"<!ENTITY" in xml_bytes:
        raise FeedError("The feed contains a DOCTYPE/ENTITY declaration, which we do not accept.")
    d = feedparser.parse(xml_bytes)
    if not (d.get("version") or "").startswith("rss"):
        why = f" ({d.bozo_exception})" if d.get("bozo") and d.get("bozo_exception") else ""
        raise FeedError(f"DRAP's answer was not an RSS feed{why}.")
    items = []
    for e in d.entries:
        title = " ".join((e.get("title") or "").split())
        link = (e.get("link") or "").strip()
        if not title or not link:
            continue
        m = _ALERT_NO.match(title)
        p = e.get("published_parsed")
        items.append(FeedItem(m[1] if m else None, title, link, (e.get("published") or "").strip() or None,
                              date(p.tm_year, p.tm_mon, p.tm_mday) if p else None))
    return items


def fetch_feed() -> bytes:
    """GET the feed. Raises FeedError on any network problem (the app keeps working offline)."""
    try:
        with httpx.Client(timeout=TIMEOUT_S, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
            with client.stream("GET", FEED_URL) as r:
                if r.status_code != 200:
                    raise FeedError(f"DRAP's website answered with HTTP {r.status_code}.")
                data = b""
                for chunk in r.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise FeedError("DRAP's feed was unexpectedly large.")
                return data
    except httpx.HTTPError as e:
        raise FeedError("Can't reach dra.gov.pk. Check the internet connection.") from e
