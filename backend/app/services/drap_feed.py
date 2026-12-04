"""Find DRAP notices that are not saved yet, from DRAP's official product-recall RSS feed.

What we found (4 Dec 2026): dra.gov.pk has no documented API. It publishes an RSS 2.0 feed for the
"Product Recalls" category; robots.txt only disallows /wp-admin/. The feed has titles, links and dates,
but no batch numbers. So the feed is used only to *list* new notices with their DRAP links. A person opens
each link, copies the batch numbers and saves them (form, import file or seed). Nothing here writes alerts.

One small request per button press, with a timeout and a size limit. Network access stays in this module.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

FEED_URL = "https://www.dra.gov.pk/category/safety_info/product_recalls/feed/"
TIMEOUT_S = 15
MAX_BYTES = 2 * 1024 * 1024
USER_AGENT = "DawaCheckRx/1.0 (checks for new DRAP recall notices; one request per user action)"
_ALERT_NO = re.compile(r"^\s*(\d{1,4})\s*[.):\-]")


class FeedError(Exception):
    pass


@dataclass(frozen=True)
class FeedItem:
    alert_no: str | None
    title: str
    link: str
    published: str | None


def parse_feed(xml_bytes: bytes) -> list[FeedItem]:
    """Pure: RSS 2.0 bytes -> items. Raises FeedError if it is not an RSS feed."""
    if b"<!DOCTYPE" in xml_bytes[:2048] or b"<!ENTITY" in xml_bytes:
        raise FeedError("The feed contains a DOCTYPE/ENTITY declaration, which we do not accept.")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        raise FeedError(f"DRAP's feed could not be read ({e}).") from e
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise FeedError("DRAP's answer was not an RSS feed.")
    items = []
    for it in channel.findall("item"):
        title = " ".join((it.findtext("title") or "").split())
        link = (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        m = _ALERT_NO.match(title)
        items.append(FeedItem(m[1] if m else None, title, link, (it.findtext("pubDate") or "").strip() or None))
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
