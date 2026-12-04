"""The trusted DRAP alert records in SQLite (the only table batch matching reads).

Written by: the startup seed sync, the import file/endpoint, the form, and approval of a discovered DRAP notice
(drap_discovery.approve). Discovery itself never writes here: DRAP's batch tables are hand-made HTML (columns swap,
cells run together, characters break), so extracted batches wait in drap_discoveries until a person approves them.
Every write is recorded in drap_events (history).
"""
import json
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, AlertBatch, DrapEvent
from app.schemas import AlertIn, AlertOut, AlertsResponse
from app.services.matcher import batch_norm

# Sources a person entered or approved. The seed sync never overwrites these, so a correction made in the app
# survives a restart (it used to be reverted to the seed file's version).
PERSON_SOURCES = {"manual", "import", "drap_review"}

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


def apply(alert: Alert, data: AlertIn, source: str) -> str:
    """Update an existing alert from data. Returns "updated" or "unchanged"."""
    new = data.model_dump(exclude={"batch_nos"})
    same_fields = all(getattr(alert, f) == new[f] for f in FIELDS)
    same_batches = [b.batch_no for b in alert.batches] == data.batch_nos and all(
        b.batch_norm == batch_norm(b.batch_no) for b in alert.batches)  # batch_norm rules may have changed
    if same_fields and same_batches:
        return "unchanged"
    for f in FIELDS:
        setattr(alert, f, new[f])
    alert.source = source
    if not same_batches:
        _set_batches(alert, data.batch_nos)
    return "updated"


def upsert(db: Session, data: AlertIn, source: str) -> tuple[Alert, str]:
    """Insert or update by (alert_no, product). Returns (alert, "added" | "updated" | "unchanged" | "kept").
    Never deletes other alerts, so alerts added through the form survive a re-seed. The seed sync ("seed")
    leaves alerts a person entered or approved alone ("kept")."""
    alert = find(db, data)
    if alert is None:
        return add(db, data, source), "added"
    if source == "seed" and alert.source in PERSON_SOURCES:
        return alert, "kept"
    return alert, apply(alert, data, source)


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
    counts = {"added": 0, "updated": 0, "unchanged": 0, "kept": 0}
    for item in items:
        alert, how = upsert(db, item, source)
        counts[how] += 1
        if how in ("added", "updated"):
            log_event(db, f"{source}_{how}", alert)
    return counts


def log_event(db: Session, event: str, alert: Alert | None = None, discovery_id: int | None = None,
              detail: dict | None = None) -> None:
    """One line of history (drap_events). For an alert, its number, product and batches are recorded too."""
    if alert is not None:
        db.flush()
        detail = {"alert_no": alert.alert_no, "product_name": alert.product_name,
                  "batch_nos": [b.batch_no for b in alert.batches], **(detail or {})}
    db.add(DrapEvent(event=event, discovery_id=discovery_id, alert_id=alert.id if alert is not None else None,
                     detail=detail))


def out(a: Alert) -> AlertOut:
    return AlertOut(
        id=a.id, alert_no=a.alert_no, alert_date=a.alert_date, product_name=a.product_name,
        generic_name=a.generic_name, manufacturer=a.manufacturer, classification=a.classification,
        reason=a.reason, source_url=a.source_url, verified_on=a.verified_on, source=a.source or "manual",
        batch_nos=[b.batch_no for b in a.batches], discovery_id=a.discovery_id,
    )


def listing(db: Session) -> AlertsResponse:
    alerts = list(db.scalars(select(Alert).order_by(Alert.id)))
    verified = [a.verified_on for a in alerts if a.verified_on]
    return AlertsResponse(alerts=[out(a) for a in alerts], count=len(alerts),
                          last_verified=max(verified) if verified else None)
