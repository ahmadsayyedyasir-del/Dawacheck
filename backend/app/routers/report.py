"""GET /api/checks/{id}/report: a printable A4 page for the pharmacist."""
from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.routers.checks import api_error, get_check
from app.services.report import build_report_html

router = APIRouter()


@router.get("/checks/{check_id}/report", response_class=HTMLResponse)
def check_report(check_id: int, db: Session = Depends(get_db)):
    check = get_check(db, check_id)
    if check.status != "compared" or not check.compare_json:
        raise api_error(422, "validation", "Run the comparison first, then open the report.")

    # Only these fields are copied. raw_json is never read, so no patient name can reach the page.
    lines = [
        {
            "line_no": ln.line_no,
            "drug_text": ln.drug_text,
            "strength": ln.strength,
            "frequency_raw": ln.frequency_raw,
            "duration_raw": ln.duration_raw,
        }
        for ln in check.lines
        if ln.confirmed
    ]
    packs = [
        {
            "id": p.id,
            "brand_name": p.brand_name,
            "strength": p.strength,
            "batch_no": p.batch_no,
            "exp_raw": p.exp_raw,
            "alert_status": p.alert_status,
            "expiry_status": p.expiry_status,
            "alert_no": p.alert.alert_no if p.alert and p.alert_status in ("ALERT_MATCH", "POSSIBLE_MATCH") else None,
        }
        for p in check.packs
    ]
    html = build_report_html(check.id, check.created_at.strftime("%d %b %Y"), lines, packs, check.compare_json)
    return HTMLResponse(html)