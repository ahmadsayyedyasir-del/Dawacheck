from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert, AlertBatch
from app.schemas import AlertIn, AlertOut, AlertsResponse
from app.services.matcher import batch_norm

router = APIRouter()


def add_alert(db: Session, data: AlertIn) -> Alert:
    """Used by POST /alerts and by the startup seed loader."""
    alert = Alert(**data.model_dump(exclude={"batch_nos"}))
    alert.batches = [AlertBatch(batch_no=b, batch_norm=batch_norm(b)) for b in data.batch_nos]
    db.add(alert)
    return alert


def alert_out(a: Alert) -> AlertOut:
    return AlertOut(
        id=a.id, alert_no=a.alert_no, alert_date=a.alert_date, product_name=a.product_name,
        generic_name=a.generic_name, manufacturer=a.manufacturer, classification=a.classification,
        reason=a.reason, source_url=a.source_url, batch_nos=[b.batch_no for b in a.batches],
    )


@router.get("/alerts", response_model=AlertsResponse)
def list_alerts(db: Session = Depends(get_db)):
    return AlertsResponse(alerts=[alert_out(a) for a in db.scalars(select(Alert).order_by(Alert.id))])


@router.post("/alerts", response_model=AlertOut)
def create_alert(body: AlertIn, db: Session = Depends(get_db)):
    alert = add_alert(db, body)
    db.commit()
    db.refresh(alert)
    return alert_out(alert)
