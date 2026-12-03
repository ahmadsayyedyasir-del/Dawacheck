"""Checks: create, packs, get (P2). Prescription, compare and speak come in P4/P5."""
from datetime import date, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert, AlertBatch, Check, Pack
from app.schemas import AlertRef, CheckCreated, CheckOut, LineOut, PackOut, PacksResponse
from app.services.expiry import expiry_status, parse_expiry
from app.services.extract import extract_packs
from app.services.matcher import AlertBatchRef, alert_status, batch_norm

router = APIRouter()

MAX_BYTES = 5 * 1024 * 1024
MAX_PACK_FILES = 4


def api_error(status: int, code: str, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, "detail": detail})


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_images(files: list[UploadFile] | None, min_n: int, max_n: int) -> list[tuple[bytes, str]]:
    """Validate uploads (SPEC 9 file rules). Returns (bytes, mime) in upload order."""
    files = [f for f in (files or []) if f.filename]
    if not files:
        raise api_error(400, "bad_file", "No photo was uploaded.")
    if not min_n <= len(files) <= max_n:
        raise api_error(400, "bad_file", f"Upload {min_n} to {max_n} photos (got {len(files)}).")
    out = []
    for f in files:
        data = f.file.read(MAX_BYTES + 1)
        name = f.filename
        if not data:
            raise api_error(400, "bad_file", f"{name} is empty.")
        if len(data) > MAX_BYTES:
            raise api_error(400, "bad_file", f"{name} is larger than 5 MB.")
        declared = (f.content_type or "").lower()
        if declared not in ("image/jpeg", "image/png", "image/webp") or _sniff(data) != declared:
            raise api_error(400, "bad_file", f"{name} must be a JPEG, PNG or WebP photo.")
        out.append((data, declared))
    return out


def get_check(db: Session, check_id: int) -> Check:
    check = db.get(Check, check_id)
    if check is None:
        raise api_error(404, "not_found", f"Check {check_id} does not exist.")
    return check


def pack_out(p: Pack) -> PackOut:
    raw = p.raw_json or {}
    alert = None
    if p.alert is not None and p.alert_status in ("ALERT_MATCH", "POSSIBLE_MATCH"):
        alert = AlertRef(alert_no=p.alert.alert_no, classification=p.alert.classification, source_url=p.alert.source_url)
    return PackOut(
        id=p.id, image_index=p.image_index, brand_name=p.brand_name, generic_name=p.generic_name,
        strength=p.strength, dosage_form=p.dosage_form, batch_no=p.batch_no, exp_raw=p.exp_raw,
        mfg_raw=raw.get("mfg_raw"), reg_no=p.reg_no, manufacturer=raw.get("manufacturer"),
        has_2d_barcode=p.has_2d_barcode, legibility=p.legibility, confidence=p.confidence,
        alert_status=p.alert_status, alert=alert, expiry_status=p.expiry_status, exp_date=p.exp_date,
    )


@router.post("/checks", response_model=CheckCreated)
def create_check(db: Session = Depends(get_db)):
    check = Check(status="new")
    db.add(check)
    db.commit()
    return CheckCreated(check_id=check.id)


@router.post("/checks/{check_id}/packs", response_model=PacksResponse)
def upload_packs(check_id: int, images: list[UploadFile] | None = File(None), db: Session = Depends(get_db)):
    check = get_check(db, check_id)
    imgs = read_images(images, 1, MAX_PACK_FILES)
    result = extract_packs(imgs)  # GeminiError is turned into 502/504 by main.py
    scan = result.scan

    refs = [
        AlertBatchRef(alert_id=b.alert_id, batch_norm=b.batch_norm, product_name=name)
        for b, name in db.execute(select(AlertBatch, Alert.product_name).join(Alert))
    ]
    today = date.today()

    db.execute(delete(Pack).where(Pack.check_id == check.id))  # each upload replaces the packs
    db.expire(check, ["packs"])
    rows = []
    for item in scan.items:
        if scan.image_issue != "none":
            status, alert_id = "UNREADABLE", None  # decision 8: bad photo, no verdict
        else:
            status, alert_id = alert_status(item.batch_no, item.confidence, item.brand_name, refs)
        exp_date = parse_expiry(item.exp_raw)
        rows.append(Pack(
            check_id=check.id, image_index=item.image_index, brand_name=item.brand_name,
            generic_name=item.generic_name, strength=item.strength, dosage_form=item.dosage_form,
            batch_no=item.batch_no, batch_norm=batch_norm(item.batch_no), exp_raw=item.exp_raw,
            exp_date=exp_date, reg_no=item.reg_no, has_2d_barcode=item.has_2d_barcode,
            legibility=item.legibility, confidence=item.confidence, alert_status=status, alert_id=alert_id,
            expiry_status=expiry_status(exp_date, today), raw_json=item.model_dump(),
        ))
    db.add_all(rows)
    if result.model_id:
        check.model_id = result.model_id
    check.latency_ms = result.latency_ms
    db.commit()
    for r in rows:
        db.refresh(r)
    return PacksResponse(
        packs=[pack_out(r) for r in sorted(rows, key=lambda r: (r.image_index, r.id))],
        image_issue=scan.image_issue,
        retake_advice=scan.retake_advice if scan.image_issue != "none" else None,
        cached=result.cached,
    )


@router.get("/checks/{check_id}", response_model=CheckOut)
def read_check(check_id: int, db: Session = Depends(get_db)):
    c = get_check(db, check_id)
    created = c.created_at.replace(tzinfo=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return CheckOut(
        check_id=c.id, created_at=created, status=c.status, overall=c.overall, model_id=c.model_id,
        urdu_summary=c.urdu_summary,
        lines=[LineOut.model_validate(line, from_attributes=True) for line in c.lines],
        packs=[pack_out(p) for p in c.packs],
        compare=c.compare_json,
    )
