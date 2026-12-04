"""DRAP alerts: list, add one (form), import many (file), delete a manual one, and look for new DRAP notices."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import SEED_ALERTS
from app.db import get_db
from app.models import Alert, Pack
from app.schemas import AlertIn, AlertOut, AlertsImport, AlertsResponse, DrapNotice, DrapUpdatesOut, ImportReport
from app.services import alerts_store, drap_feed

router = APIRouter()


def _err(status: int, code: str, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, "detail": detail})


def add_alert(db: Session, data: AlertIn) -> Alert:
    """Kept for the startup seed loader and older callers."""
    return alerts_store.add(db, data, "seed")


@router.get("/alerts", response_model=AlertsResponse)
def list_alerts(db: Session = Depends(get_db)):
    return alerts_store.listing(db)


@router.post("/alerts", response_model=AlertOut)
def create_alert(body: AlertIn, db: Session = Depends(get_db)):
    if alerts_store.find(db, body) is not None:
        raise _err(409, "duplicate", f"Alert {body.alert_no} for {body.product_name} is already saved.")
    alert = alerts_store.add(db, body, "manual")
    alerts_store.log_event(db, "manual_added", alert)
    db.commit()
    db.refresh(alert)
    return alerts_store.out(alert)


@router.post("/alerts/import", response_model=ImportReport)
def import_alerts(body: AlertsImport, db: Session = Depends(get_db)):
    """Add or update many alerts at once (same format as seed/alerts.json). All or nothing."""
    results = [alerts_store.upsert(db, item, "import") for item in body.alerts]
    for alert, how in results:
        if how in ("added", "updated"):
            alerts_store.log_event(db, f"import_{how}", alert)
    db.commit()
    counts = {k: sum(1 for _, s in results if s == k) for k in ("added", "updated", "unchanged")}
    return ImportReport(**counts, alerts=[alerts_store.out(a) for a, _ in results])


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db)):
    """Remove an alert entered by mistake. Seed alerts come back on restart, so they are edited in the seed file.
    An alert approved from a DRAP notice can be deleted too; the notice keeps its history."""
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise _err(404, "not_found", f"Alert {alert_id} does not exist.")
    if alert.source == "seed":
        raise _err(422, "validation", "This alert comes from backend/seed/alerts.json. Edit that file instead.")
    # Old checks keep their status, but no longer point at the deleted record.
    db.execute(update(Pack).where(Pack.alert_id == alert_id).values(alert_id=None))
    alerts_store.log_event(db, "deleted", alert)
    db.delete(alert)
    db.commit()
    return {"deleted": alert_id}


@router.get("/alerts/drap-updates", response_model=DrapUpdatesOut)
def drap_updates(db: Session = Depends(get_db)):
    """Read DRAP's official recall RSS feed and say which notices are not saved here yet. Writes nothing."""
    try:
        items = drap_feed.parse_feed(drap_feed.fetch_feed())
    except drap_feed.FeedError as e:
        raise _err(502, "drap_unreachable", str(e)) from e
    saved = {a.strip().upper() for a in db.scalars(select(Alert.alert_no))}
    pending = alerts_store.pending_review(SEED_ALERTS)
    notices = [
        DrapNotice(alert_no=i.alert_no, title=i.title, link=i.link, published=i.published,
                   in_database=bool(i.alert_no and i.alert_no.upper() in saved),
                   review_note=pending.get(i.alert_no or ""))
        for i in items
    ]
    missing = sum(1 for n in notices if not n.in_database)
    return DrapUpdatesOut(
        feed_url=drap_feed.FEED_URL,
        checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        notices=notices, missing_count=missing,
        note=("DRAP's feed lists notices but no batch numbers. Open each missing notice, copy its batch numbers "
              "and save it with the form below, or add it to an import file."),
    )
