"""Find DRAP alerts automatically, keep them for a person to verify, and copy approved batches into `alerts`.

    discover  ->  extract  ->  review (approve / edit / reject / keep pending)  ->  alerts table  ->  matching

Discovery reads four official DRAP sources (RSS feed, Recall Alerts page, All Updates page, Safety Alerts page)
and, for new or changed recall notices, the alert PDF. Extraction is deterministic (drap_extract.py). Nothing
found here is used for batch matching until a person approves it: discovered records live in drap_discoveries,
and only approve() writes to alerts. Gemini is not used anywhere in this pipeline.

Politeness (DRAP is a government site): robots.txt is read first and obeyed, there is a pause between requests,
a hard cap on requests per run, a size cap per response, only dra.gov.pk is ever contacted, and the API refuses
a new run within DRAP_MIN_INTERVAL_S of the last one. A run that cannot reach a source records the error and
keeps what the other sources gave.
"""
from __future__ import annotations

import time
import urllib.robotparser
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, DrapDiscovery, DrapEvent, DrapRun, utcnow
from app.schemas import DRAP_HOSTS, AlertIn
from app.services import alerts_store, drap_feed
from app.services import drap_extract as X
from app.services.matcher import batch_norm

BASE = "https://www.dra.gov.pk"
ROBOTS_URL = f"{BASE}/robots.txt"
RECALL_PAGE = f"{BASE}/category/safety_info/product_recalls/recall_alerts/"
ALL_UPDATES = f"{BASE}/all-updates/"
SAFETY_PAGE = f"{BASE}/category/safety_info/safety_communication/safety_updates/"
USER_AGENT = "DawaCheckRx/1.0 (finds new DRAP alerts for human review; low request rate)"
TIMEOUT_S = 20
MAX_BYTES = 8 * 1024 * 1024
MAX_PDFS = 12
MAX_SINGLE_PAGES = 3      # older alerts read one page at a time per run
MAX_RECALL_PAGES = 5
ALERT_KINDS = (X.KIND_RECALL, X.KIND_RAPID)
OPEN_STATUSES = ("pending", "deferred")


class FetchError(Exception):
    pass


@dataclass
class Response:
    status: int
    content_type: str
    body: bytes
    url: str


def _is_drap(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "").lower() in DRAP_HOSTS


def httpx_get(url: str) -> Response:
    """One GET with a timeout and a size cap. Redirects are followed only within dra.gov.pk."""
    try:
        with httpx.Client(timeout=TIMEOUT_S, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as c:
            with c.stream("GET", url) as r:
                if not _is_drap(str(r.url)):
                    raise FetchError(f"{url} redirected away from dra.gov.pk; not followed.")
                data = bytearray()
                for chunk in r.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise FetchError(f"{url} is larger than {MAX_BYTES // 1024 // 1024} MB; skipped.")
                return Response(r.status_code, r.headers.get("content-type", ""), bytes(data), str(r.url))
    except httpx.TimeoutException as e:
        raise FetchError(f"dra.gov.pk did not answer within {TIMEOUT_S} s ({url}).") from e
    except httpx.HTTPError as e:
        raise FetchError(f"Can't reach dra.gov.pk ({type(e).__name__}).") from e


class PoliteFetcher:
    """Every request of a run goes through here: robots.txt, host check, budget and pause."""

    def __init__(self, get: Callable[[str], Response] = httpx_get, delay_s: float = 1.5, max_requests: int = 30,
                 sleep: Callable[[float], None] = time.sleep):
        self._get, self.delay_s, self.max_requests, self._sleep = get, delay_s, max_requests, sleep
        self.requests_made = 0
        self._last: float | None = None
        self._robots: urllib.robotparser.RobotFileParser | None = None

    def _raw(self, url: str) -> Response:
        if self.requests_made >= self.max_requests:
            raise FetchError(f"Request limit for one run ({self.max_requests}) reached; the rest waits for the "
                             "next run.")
        if self._last is not None and self.delay_s > 0:
            wait = self.delay_s - (time.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
        self.requests_made += 1
        try:
            return self._get(url)
        finally:
            self._last = time.monotonic()

    def has_budget(self, n: int) -> bool:
        return self.requests_made + n <= self.max_requests

    def _allowed(self, url: str) -> bool:
        if self._robots is None:
            rp = urllib.robotparser.RobotFileParser(ROBOTS_URL)
            r = self._raw(ROBOTS_URL)
            if r.status == 200:
                rp.parse(r.body.decode("utf-8", "replace").splitlines())
            elif r.status in (404, 410):
                rp.allow_all = True
            else:  # robots.txt unavailable: assume nothing is allowed (RFC 9309, section 2.3.1.4)
                rp.disallow_all = True
            self._robots = rp
        return self._robots.can_fetch(USER_AGENT, url)

    def fetch(self, url: str) -> bytes:
        if not _is_drap(url):
            raise FetchError(f"Only https://dra.gov.pk is contacted, not {url}.")
        if not self._allowed(url):
            raise FetchError(f"robots.txt of dra.gov.pk does not allow {url}; skipped.")
        r = self._raw(url)
        if r.status != 200:
            raise FetchError(f"dra.gov.pk answered HTTP {r.status} for {url}.")
        return r.body


# ---------- the discovery run ----------

@dataclass
class _Found:
    url: str
    title: str
    alert_no: str | None
    kind: str
    published: date | None
    via: set[str] = field(default_factory=set)
    page: X.AlertPage | None = None


def last_run(db: Session) -> DrapRun | None:
    return db.scalars(select(DrapRun).order_by(DrapRun.id.desc()).limit(1)).first()


def seconds_until_allowed(db: Session, min_interval_s: int, now: datetime | None = None) -> int:
    run = last_run(db)
    if run is None:
        return 0
    left = (run.started_at + timedelta(seconds=min_interval_s) - (now or utcnow())).total_seconds()
    return max(0, int(left + 0.999))


def run_discovery(db: Session, fetcher: PoliteFetcher, pages: int = 1, fetch_pdfs: bool = True) -> DrapRun:
    run = DrapRun(status="running")
    db.add(run)
    db.flush()
    errors: list[dict] = []
    found: dict[str, _Found] = {}
    skipped = 0

    def note(url, title, alert_no, kind, published, via, page=None):
        f = found.setdefault(url, _Found(url, title, alert_no, kind, published))
        f.via.add(via)
        f.title = f.title or title
        f.alert_no = f.alert_no or alert_no
        f.published = f.published or published
        if page is not None and f.page is None:
            f.page = page

    def source(name: str, url: str) -> bytes | None:
        try:
            return fetcher.fetch(url)
        except FetchError as e:
            errors.append({"source": name, "url": url, "error": str(e)})
            return None

    # 1. RSS feed (feedparser)
    if (body := source("rss", drap_feed.FEED_URL)) is not None:
        try:
            for it in drap_feed.parse_feed(body):
                url = X.norm_url(it.link)
                note(url, it.title, it.alert_no, X.kind_of(it.title, url), it.published_on, "rss")
        except drap_feed.FeedError as e:
            errors.append({"source": "rss", "url": drap_feed.FEED_URL, "error": str(e)})
    # 2. Recall Alerts category pages: full content of each alert
    for n in range(1, max(1, min(pages, MAX_RECALL_PAGES)) + 1):
        url = RECALL_PAGE if n == 1 else f"{RECALL_PAGE}page/{n}/"
        if (body := source("recall_page", url)) is None:
            break
        for pg in X.parse_category(body, url)[0]:
            note(pg.url, pg.title, pg.alert_no, pg.kind, pg.published, "recall_page", pg)
    # 3. All Updates: titles, links and dates of everything DRAP posts
    if (body := source("all_updates", ALL_UPDATES)) is not None:
        for it in X.parse_all_updates(body, ALL_UPDATES):
            if it.kind == X.KIND_OTHER:
                skipped += 1  # tenders, careers, regulatory news: not medicine alerts
                continue
            note(it.url, it.title, it.alert_no, it.kind, it.published, "all_updates")
    # 4. Safety Alerts page (safety communications: no batch numbers)
    if (body := source("safety_page", SAFETY_PAGE)) is not None:
        for pg in X.parse_category(body, SAFETY_PAGE)[0]:
            note(pg.url, pg.title, pg.alert_no, X.KIND_SAFETY, pg.published, "safety_page", pg)

    counts = {"found": len(found), "new": 0, "changed": 0, "unchanged": 0, "already_saved": 0,
              "needs_review": 0, "not_read_yet": 0, "skipped_not_alerts": skipped, "pdfs_read": 0}
    pdfs = singles = 0
    for f in sorted(found.values(), key=lambda f: (-(int(f.alert_no) if f.alert_no else 0), f.url)):
        d = _existing(db, f)
        page = f.page
        if page is None and f.kind in ALERT_KINDS and (d is None or d.extraction_status == "not_extracted"):
            # Listed by the feed / All Updates but not on the Recall pages read in this run (an older alert).
            # A few are read one by one; the rest wait (or are read in bulk with more Recall pages).
            if singles < MAX_SINGLE_PAGES and fetcher.has_budget(2):
                singles += 1
                try:
                    page = X.parse_alert_page(fetcher.fetch(f.url), f.url)
                    f.via.add("alert_page")
                except FetchError as e:
                    errors.append({"source": "alert_page", "url": f.url, "error": str(e)})
            if page is None:
                counts["not_read_yet"] += 1
        if d is None:
            d = DrapDiscovery(source_url=f.url, alert_no=f.alert_no, title=f.title, kind=f.kind,
                              published_on=f.published, found_via=sorted(f.via),
                              review_status="pending" if f.kind in ALERT_KINDS else "not_applicable")
            db.add(d)
            db.flush()
            _event(db, "discovered", discovery=d, detail={"via": sorted(f.via), "title": f.title})
            counts["new"] += 1
        else:
            d.last_seen_at = utcnow()
            d.found_via = sorted(set(d.found_via or []) | f.via)
            if d.source_url != f.url:  # DRAP changed the page address (e.g. "auto-draft-2")
                _event(db, "url_changed", discovery=d, detail={"from": d.source_url, "to": f.url})
                d.source_url = f.url
        if page is not None:
            changed = page.content_hash != d.content_hash
            old_pdf = X.PdfCheck(**d.pdf_check) if d.pdf_check else None
            want_pdf = (fetch_pdfs and f.kind in ALERT_KINDS and page.pdf_url is not None
                        and (changed or old_pdf is None or old_pdf.status == "error"))
            pdf = None if changed else old_pdf   # an unchanged page keeps its earlier PDF result
            fetched = False
            if want_pdf and pdfs < MAX_PDFS and fetcher.has_budget(1):
                pdfs += 1
                fetched = True
                try:
                    pdf = X.parse_pdf(fetcher.fetch(page.pdf_url))
                    counts["pdfs_read"] += 1
                except FetchError as e:
                    pdf = X.PdfCheck("error", detail=str(e))
            if changed or fetched:
                had_content = d.content_hash is not None
                _apply_extraction(d, page, pdf, f.kind)
                if changed and had_content:
                    counts["changed"] += 1
                    _event(db, "content_changed", discovery=d,
                           detail={"extraction_status": d.extraction_status, "was": d.review_status})
                    if d.review_status in ("approved", "already_saved", "rejected"):
                        # Approved alerts stay in use (a person verified them); the change needs a new review.
                        d.changed_after_review = True
                        d.review_status = "pending"
                else:
                    _event(db, "extracted" if changed else "pdf_checked", discovery=d,
                           detail={"extraction_status": d.extraction_status,
                                   "products": len(d.extracted["products"]),
                                   "pdf": d.pdf_check["status"] if d.pdf_check else None})
            else:
                counts["unchanged"] += 1
        if _mark_already_saved(db, d):
            counts["already_saved"] += 1
        if d.review_status in OPEN_STATUSES and d.extraction_status == "needs_review":
            counts["needs_review"] += 1

    run.requests_made = fetcher.requests_made
    run.errors = errors
    run.summary = counts
    run.finished_at = utcnow()
    run.status = "failed" if not found and errors else ("partial" if errors else "ok")
    db.commit()
    return run


def _existing(db: Session, f: _Found) -> DrapDiscovery | None:
    d = db.scalars(select(DrapDiscovery).where(DrapDiscovery.source_url == f.url)).first()
    if d is None and f.alert_no and f.kind in ALERT_KINDS:
        d = db.scalars(select(DrapDiscovery).where(DrapDiscovery.alert_no == f.alert_no,
                                                   DrapDiscovery.kind.in_(ALERT_KINDS))).first()
    return d


def _apply_extraction(d: DrapDiscovery, page: X.AlertPage, pdf: X.PdfCheck | None, kind: str) -> None:
    issues = list(page.issues)
    if pdf is not None:
        issues += X.cross_check_pdf(page, pdf)
    elif kind in ALERT_KINDS:
        issues.append("The DRAP PDF was not read in this run, so the batches are not cross-checked.")
    products = []
    for p in page.products:
        row = asdict(p)
        row["include"] = bool(p.batch_nos)
        products.append(row)
    d.title = page.title or d.title
    d.alert_no = page.alert_no or d.alert_no
    d.published_on = page.published or d.published_on
    d.action_date, d.drap_ref, d.pdf_url = page.action_date, page.drap_ref, page.pdf_url
    d.classification = page.classification
    d.extracted = {"products": products, "issues": issues, "problem": page.problem}
    d.pdf_check = None if pdf is None else {"status": pdf.status, "batch_nos": pdf.batch_nos,
                                            "unreadable": pdf.unreadable, "drap_ref": pdf.drap_ref,
                                            "detail": pdf.detail}
    if kind not in ALERT_KINDS:
        d.extraction_status = "no_batches"
    elif not products or issues or any(p["issues"] for p in products):
        d.extraction_status = "needs_review"
    else:
        d.extraction_status = "complete"
    d.content_hash = page.content_hash


# ---------- comparing with the trusted alerts ----------

def saved_for(db: Session, alert_no: str | None) -> list[Alert]:
    if not alert_no:
        return []
    return list(db.scalars(select(Alert).where(func.upper(Alert.alert_no) == alert_no.strip().upper())
                           .order_by(Alert.id)))


def match_saved(saved: list[Alert], product_name: str) -> Alert | None:
    """The saved alert of the same DRAP notice for this product: same name, else the same brand word."""
    key = " ".join(product_name.lower().split())
    for a in saved:
        if " ".join(a.product_name.lower().split()) == key:
            return a
    for a in saved:
        if X.named_in(product_name, a.product_name) and X.named_in(a.product_name, product_name):
            return a
    return None


def _norms(batches: list[str]) -> set[str]:
    return {n for n in (batch_norm(b) for b in batches) if n}


def _mark_already_saved(db: Session, d: DrapDiscovery) -> bool:
    """A pending notice whose every product is already saved with exactly the same batches (e.g. from the seed
    file a person built from the same page) needs no new approval. Anything different stays pending."""
    if d.review_status != "pending" or d.changed_after_review or d.draft or d.kind not in ALERT_KINDS:
        return False
    products = (d.extracted or {}).get("products") or []
    if not products or any(p["unreadable_batches"] or not p["batch_nos"] for p in products):
        return False
    saved = saved_for(db, d.alert_no)
    for p in products:
        a = match_saved(saved, p["product_name"])
        if a is None or _norms([b.batch_no for b in a.batches]) != _norms(p["batch_nos"]):
            return False
    d.review_status = "already_saved"
    _event(db, "matches_saved_alert", discovery=d, detail={"alert_ids": [a.id for a in saved]})
    return True


# ---------- review actions ----------

class ReviewError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def save_draft(db: Session, d: DrapDiscovery, products: list[dict], note: str | None) -> None:
    if d.kind not in ALERT_KINDS:
        raise ReviewError(422, "validation", "Safety communications have no batch numbers to edit.")
    d.draft = {"products": products}
    if note is not None:
        d.review_note = note
    _event(db, "edited", discovery=d, detail={"products": [_short(p) for p in products]})
    db.commit()


def approve(db: Session, d: DrapDiscovery, products: list[dict], source_checked: bool, note: str | None,
            alert_no: str | None = None, alert_date: date | None = None) -> list[Alert]:
    """Copy the reviewed products into the trusted alerts table. Every included product must have at least one
    batch number, and the reviewer must confirm they compared the batches with the DRAP page or PDF."""
    if d.kind not in ALERT_KINDS:
        raise ReviewError(422, "validation", "Only recall and rapid alerts with batch numbers can be approved.")
    if d.review_status == "approved" and not d.changed_after_review:
        raise ReviewError(409, "already_reviewed", "This notice is already approved.")
    if not source_checked:
        raise ReviewError(422, "validation", "Confirm that you compared every batch number with the DRAP page or "
                                             "PDF before approving.")
    chosen = [p for p in products if p.get("include", True)]
    if not chosen:
        raise ReviewError(422, "validation", "Include at least one product with its batch numbers.")
    number = (alert_no or d.alert_no or "").strip()
    if not number:
        raise ReviewError(422, "validation", "The DRAP alert number is missing; type it from the DRAP page.")
    items = []
    for i, p in enumerate(chosen, start=1):
        try:
            items.append(AlertIn(
                alert_no=number, alert_date=alert_date or d.action_date or d.published_on,
                product_name=p["product_name"], generic_name=p.get("generic_name"),
                manufacturer=p.get("manufacturer"), classification=p.get("classification") or "recall",
                reason=p.get("reason") or d.title, source_url=d.source_url, verified_on=date.today(),
                batch_nos=p.get("batch_nos") or []))
        except Exception as e:  # pydantic ValidationError -> a readable message naming the product
            msg = "; ".join(err["msg"] for err in getattr(e, "errors", lambda: [])()) or str(e)
            raise ReviewError(422, "validation", f"Product {i} ({p.get('product_name') or 'no name'}): {msg}") from e
    saved = saved_for(db, number)
    alerts = []
    for item in items:
        target = alerts_store.find(db, item) or match_saved(saved, item.product_name)
        if target is None:
            alert, how = alerts_store.add(db, item, "drap_review"), "added"
        else:
            alert, how = target, alerts_store.apply(target, item, "drap_review")
        alert.discovery_id = d.id
        db.flush()
        alerts.append(alert)
        _event(db, f"alert_{how}", discovery=d, alert_id=alert.id,
               detail={"alert_no": number, "product_name": item.product_name, "batch_nos": item.batch_nos})
    d.review_status = "approved"
    d.reviewed_at = utcnow()
    d.review_note = note
    d.changed_after_review = False
    d.approved_payload = {"alert_no": number, "products": [item.model_dump(mode="json") for item in items]}
    d.draft = {"products": products}
    _event(db, "approved", discovery=d, detail={"alert_ids": [a.id for a in alerts], "note": note})
    db.commit()
    return alerts


def reject(db: Session, d: DrapDiscovery, reason: str) -> None:
    if d.review_status == "approved" and not d.changed_after_review:
        raise ReviewError(409, "already_reviewed", "This notice is approved. To stop using its batches, delete "
                                                   "the alert from the saved list.")
    d.review_status = "rejected"
    d.reviewed_at = utcnow()
    d.review_note = reason
    _event(db, "rejected", discovery=d, detail={"reason": reason})
    db.commit()


def defer(db: Session, d: DrapDiscovery, note: str | None) -> None:
    if d.review_status == "approved" and not d.changed_after_review:
        raise ReviewError(409, "already_reviewed", "This notice is approved already.")
    d.review_status = "deferred"
    d.reviewed_at = utcnow()
    if note:
        d.review_note = note
    _event(db, "kept_pending", discovery=d, detail={"note": note})
    db.commit()


# ---------- history ----------

def _short(p: dict) -> dict:
    return {"product_name": p.get("product_name"), "batch_nos": p.get("batch_nos"), "include": p.get("include", True)}


def _event(db: Session, event: str, discovery: DrapDiscovery | None = None, alert_id: int | None = None,
           detail: dict | None = None) -> None:
    db.add(DrapEvent(event=event, discovery_id=discovery.id if discovery is not None else None,
                     alert_id=alert_id, detail=detail))
