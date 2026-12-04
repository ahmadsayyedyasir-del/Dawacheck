"""DRAP alert records in SQLite: one upsert used by the startup seed sync, the import file/endpoint and the form.

Why not scrape batch numbers automatically? DRAP has no official API. Its RSS feed lists new notices but has no
batch numbers, and the batch tables on the alert pages are hand-made HTML (cells run together, columns swap, and
some characters are corrupted). A wrong batch number is worse than a late one, so a person copies the batches from
the DRAP page into an alert record (with source_url and verified_on), and this module stores it. See drap_feed.py
for the automatic part: finding DRAP notices that are not saved yet.
"""
import json
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, AlertBatch
from app.schemas import AlertIn, AlertOut, AlertsResponse
from app.services.matcher import batch_norm

FIELDS = ("alert_no", "alert_date", "product_name", "generic_name", "manufacturer", "classification", "reason",
          "source_url", "verified_on")


def _key(alert_no: str, product_name: str) -> tuple[str, str]:
    """One record per (alert number, product): alert 64, for example, covers two products."""
    return alert_no.strip().upper(), " ".join(product_name.lower().split())


def find(db: Session, data: AlertIn) -> Alert | None:
    want = _key(data.alert_no, data.product_name)
    for a in db.scalars(select(Alert).where(func.upper(Alert.alert_no) == want[0])):
        if _key(a.alert_no, a.product_name) == want:
            return a
    return None


def _set_batches(alert: Alert, batch_nos: list[str]) -> None:
    alert.batches = [AlertBatch(batch_no=b, batch_norm=batch_norm(b)) for b in batch_nos]


def add(db: Session, data: AlertIn, source: str) -> Alert:
    alert = Alert(**data.model_dump(exclude={"batch_nos"}), source=source)
    if alert.verified_on is None and source == "manual":
        alert.verified_on = date.today()  # the person entering it from the DRAP page is the verification
    _set_batches(alert, data.batch_nos)
    db.add(alert)
    return alert


def upsert(db: Session, data: AlertIn, source: str) -> tuple[Alert, str]:
    """Insert or update by (alert_no, product). Returns (alert, "added" | "updated" | "unchanged").
    Never deletes other alerts, so alerts added through the form survive a re-seed."""
    alert = find(db, data)
    if alert is None:
        return add(db, data, source), "added"
    new = data.model_dump(exclude={"batch_nos"})
    same_fields = all(getattr(alert, f) == new[f] for f in FIELDS)
    same_batches = [b.batch_no for b in alert.batches] == data.batch_nos and all(
        b.batch_norm == batch_norm(b.batch_no) for b in alert.batches)  # batch_norm rules may have changed
    if same_fields and same_batches:
        return alert, "unchanged"
    for f in FIELDS:
        setattr(alert, f, new[f])
    alert.source = source
    if not same_batches:
        _set_batches(alert, data.batch_nos)
    return alert, "updated"


def load_file(path: Path) -> list[AlertIn]:
    """Read an alerts file (same format as seed/alerts.json). Raises ValueError with the bad entry's position."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("alerts") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise ValueError(f"{path.name}: expected {{\"alerts\": [...]}} with at least one alert")
    out = []
    for i, item in enumerate(items):
        try:
            out.append(AlertIn.model_validate(item))
        except Exception as e:  # pydantic ValidationError: report which entry failed
            raise ValueError(f"{path.name}: alert #{i + 1} ({item.get('alert_no', '?')}) is invalid: {e}") from e
    return out


def pending_review(path: Path) -> dict[str, str]:
    """Alert numbers seen on DRAP that a person looked at but could not verify yet: {alert_no: why}."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(p["alert_no"]): p.get("why", "") for p in raw.get("_pending_review", []) if "alert_no" in p}


def sync(db: Session, items: list[AlertIn], source: str) -> dict[str, int]:
    counts = {"added": 0, "updated": 0, "unchanged": 0}
    for item in items:
        counts[upsert(db, item, source)[1]] += 1
    return counts


def out(a: Alert) -> AlertOut:
    return AlertOut(
        id=a.id, alert_no=a.alert_no, alert_date=a.alert_date, product_name=a.product_name,
        generic_name=a.generic_name, manufacturer=a.manufacturer, classification=a.classification,
        reason=a.reason, source_url=a.source_url, verified_on=a.verified_on, source=a.source or "manual",
        batch_nos=[b.batch_no for b in a.batches],
    )


def listing(db: Session) -> AlertsResponse:
    alerts = list(db.scalars(select(Alert).order_by(Alert.id)))
    verified = [a.verified_on for a in alerts if a.verified_on]
    return AlertsResponse(alerts=[out(a) for a in alerts], count=len(alerts),
                          last_verified=max(verified) if verified else None)
