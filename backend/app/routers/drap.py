"""DRAP discovery and human review: "Check DRAP now", the review list, and approve / edit / reject / keep pending.

Discovered notices never reach batch matching by themselves; only POST .../approve copies batches into alerts.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Alert, DrapDiscovery, DrapEvent, DrapRun
from app.schemas import (ApproveIn, DeferIn, DiscoveriesOut, DiscoverOut, DiscoveryOut, DiscoveryProduct, DraftIn,
                         DrapEventOut, DrapRunOut, PdfCheckOut, RejectIn, SavedMatch)
from app.services import drap_discovery as disc
from app.services.matcher import batch_norm

router = APIRouter(prefix="/drap")


def make_fetcher() -> disc.PoliteFetcher:
    """Tests replace this with a fetcher that serves saved DRAP pages, so they never touch the network."""
    s = get_settings()
    return disc.PoliteFetcher(delay_s=s.DRAP_REQUEST_DELAY_S, max_requests=s.DRAP_MAX_REQUESTS)


def _err(status: int, code: str, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, "detail": detail})


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def run_out(r: DrapRun) -> DrapRunOut:
    return DrapRunOut(id=r.id, started_at=_iso(r.started_at), finished_at=_iso(r.finished_at), status=r.status,
                      requests_made=r.requests_made, summary=r.summary, errors=r.errors)


def event_out(e: DrapEvent) -> DrapEventOut:
    return DrapEventOut(id=e.id, at=_iso(e.at), discovery_id=e.discovery_id, alert_id=e.alert_id, event=e.event,
                        detail=e.detail)


def _products(raw: list[dict], saved: list[Alert]) -> list[DiscoveryProduct]:
    out = []
    for p in raw:
        prod = DiscoveryProduct.model_validate({k: v for k, v in p.items() if k in DiscoveryProduct.model_fields})
        a = disc.match_saved(saved, prod.product_name) if prod.product_name else None
        if a is not None:
            have = [b.batch_no for b in a.batches]
            prod.saved = SavedMatch(alert_id=a.id, product_name=a.product_name, batch_nos=have,
                                    source=a.source or "manual", verified_on=a.verified_on,
                                    same_batches={batch_norm(b) for b in have} ==
                                                 {batch_norm(b) for b in prod.batch_nos})
        out.append(prod)
    return out


def discovery_out(db: Session, d: DrapDiscovery, with_events: bool = False) -> DiscoveryOut:
    saved = disc.saved_for(db, d.alert_no) if d.kind in disc.ALERT_KINDS else []
    extracted = (d.extracted or {}).get("products") or []
    current = (d.draft or {}).get("products") or extracted
    return DiscoveryOut(
        id=d.id, source_url=d.source_url, alert_no=d.alert_no, title=d.title, kind=d.kind,
        published_on=d.published_on, action_date=d.action_date, drap_ref=d.drap_ref,
        classification=d.classification, pdf_url=d.pdf_url, found_via=d.found_via or [],
        discovered_at=_iso(d.discovered_at), last_seen_at=_iso(d.last_seen_at),
        extraction_status=d.extraction_status, issues=(d.extracted or {}).get("issues") or [],
        problem=(d.extracted or {}).get("problem"),
        products=_products(current, saved), extracted_products=_products(extracted, saved),
        has_draft=bool(d.draft), pdf_check=PdfCheckOut(**d.pdf_check) if d.pdf_check else None,
        review_status=d.review_status, reviewed_at=_iso(d.reviewed_at), review_note=d.review_note,
        changed_after_review=bool(d.changed_after_review),
        approved_alert_ids=[a.id for a in saved if a.discovery_id == d.id],
        events=[event_out(e) for e in d.events] if with_events else None,
    )


def _get(db: Session, discovery_id: int) -> DrapDiscovery:
    d = db.get(DrapDiscovery, discovery_id)
    if d is None:
        raise _err(404, "not_found", f"Discovered notice {discovery_id} does not exist.")
    return d


def _counts(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for status in db.scalars(select(DrapDiscovery.review_status)):
        counts[status] = counts.get(status, 0) + 1
    return counts


@router.post("/discover", response_model=DiscoverOut)
def discover(pages: int = Query(1, ge=1, le=disc.MAX_RECALL_PAGES), pdfs: bool = True,
             db: Session = Depends(get_db)):
    """Check dra.gov.pk now. New and changed notices are saved as *pending*; nothing is approved here."""
    s = get_settings()
    wait = disc.seconds_until_allowed(db, s.DRAP_MIN_INTERVAL_S)
    if wait:
        raise _err(429, "too_soon", f"DRAP was checked less than {s.DRAP_MIN_INTERVAL_S} s ago. "
                                    f"Try again in {wait} s (this keeps the load on DRAP's website low).")
    run = disc.run_discovery(db, make_fetcher(), pages=pages, fetch_pdfs=pdfs)
    if run.status == "failed":
        raise _err(502, "drap_unreachable", "No DRAP source could be read: " +
                   "; ".join(e["error"] for e in (run.errors or [])[:3]))
    return DiscoverOut(run=run_out(run), counts=_counts(db))


@router.get("/discoveries", response_model=DiscoveriesOut)
def list_discoveries(status: str | None = None, kind: str | None = None, db: Session = Depends(get_db)):
    q = select(DrapDiscovery)
    if status:
        q = q.where(DrapDiscovery.review_status.in_(status.split(",")))
    if kind:
        q = q.where(DrapDiscovery.kind.in_(kind.split(",")))
    rows = list(db.scalars(q))
    rows.sort(key=lambda d: (-(int(d.alert_no) if (d.alert_no or "").isdigit() else 0),
                             -(d.published_on.toordinal() if d.published_on else 0), d.id))
    last = disc.last_run(db)
    return DiscoveriesOut(discoveries=[discovery_out(db, d) for d in rows], counts=_counts(db),
                          last_run=run_out(last) if last else None)


@router.get("/discoveries/{discovery_id}", response_model=DiscoveryOut)
def get_discovery(discovery_id: int, db: Session = Depends(get_db)):
    return discovery_out(db, _get(db, discovery_id), with_events=True)


def _review(db: Session, discovery_id: int, action) -> DiscoveryOut:
    d = _get(db, discovery_id)
    try:
        action(d)
    except disc.ReviewError as e:
        db.rollback()
        raise _err(e.status, e.code, e.detail) from e
    db.refresh(d)
    return discovery_out(db, d, with_events=True)


@router.put("/discoveries/{discovery_id}/draft", response_model=DiscoveryOut)
def save_draft(discovery_id: int, body: DraftIn, db: Session = Depends(get_db)):
    """Save the reviewer's corrections without approving them (stays pending)."""
    products = [p.model_dump(exclude={"saved", "issues", "unreadable_batches"}) for p in body.products]
    return _review(db, discovery_id, lambda d: disc.save_draft(db, d, products, body.note))


@router.post("/discoveries/{discovery_id}/approve", response_model=DiscoveryOut)
def approve(discovery_id: int, body: ApproveIn, db: Session = Depends(get_db)):
    """The only way discovered batches become trusted: they are copied into alerts and used for matching."""
    products = [p.model_dump() for p in body.products]
    return _review(db, discovery_id, lambda d: disc.approve(db, d, products, body.source_checked, body.note,
                                                            body.alert_no, body.alert_date))


@router.post("/discoveries/{discovery_id}/reject", response_model=DiscoveryOut)
def reject(discovery_id: int, body: RejectIn, db: Session = Depends(get_db)):
    return _review(db, discovery_id, lambda d: disc.reject(db, d, body.reason.strip()))


@router.post("/discoveries/{discovery_id}/defer", response_model=DiscoveryOut)
def defer(discovery_id: int, body: DeferIn, db: Session = Depends(get_db)):
    """Keep it pending for later (also undoes a rejection)."""
    return _review(db, discovery_id, lambda d: disc.defer(db, d, body.note))


@router.get("/runs", response_model=list[DrapRunOut])
def runs(limit: int = Query(10, ge=1, le=100), db: Session = Depends(get_db)):
    return [run_out(r) for r in db.scalars(select(DrapRun).order_by(DrapRun.id.desc()).limit(limit))]


@router.get("/history", response_model=list[DrapEventOut])
def history(limit: int = Query(100, ge=1, le=1000), alert_id: int | None = None, db: Session = Depends(get_db)):
    """Import/update history: discoveries, changes on DRAP, edits, approvals, imports, form entries, seed updates."""
    q = select(DrapEvent).order_by(DrapEvent.id.desc()).limit(limit)
    if alert_id is not None:
        q = q.where(DrapEvent.alert_id == alert_id)
    return [event_out(e) for e in db.scalars(q)]
