"""Checks: create, packs, get (P2); prescription, confirm, compare (P4); speak (P5)."""
import logging
from datetime import date, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert, AlertBatch, Check, Pack, RxLineRow
from app.schemas import (AlertRef, PackItem, PackScan, CheckCreated, CheckOut, CompareLineOut, CompareOut, ExtraPackOut, LineOut,
                         LinesResponse, PackOut, PacksResponse, PrescriptionPut, PrescriptionResponse)
from app.services import compare as cmp
from app.services import schedule_ur, tts
from app.services.expiry import check_expiry
from app.services.extract import extract_packs, extract_prescription
from app.services.matcher import AlertBatchRef, batch_norm, check_batch

router = APIRouter()
log = logging.getLogger("dawacheck.checks")

MAX_BYTES = 5 * 1024 * 1024
MAX_PACK_FILES = 4
EDITABLE = ("drug_text", "strength", "frequency_raw", "duration_raw", "notes")
_ISSUE_WORDS = {"blur": "blurry", "glare": "shiny (glare)", "cropped": "cut off", "not_medicine": "not a medicine pack"}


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
        want = f"exactly {min_n} photo" if min_n == max_n == 1 else f"{min_n} to {max_n} photos"
        raise api_error(400, "bad_file", f"Upload {want} (got {len(files)}).")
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
        a = p.alert
        alert = AlertRef(alert_no=a.alert_no, classification=a.classification, source_url=a.source_url,
                         product_name=a.product_name, reason=a.reason, alert_date=a.alert_date,
                         verified_on=a.verified_on, source=a.source)
    return PackOut(
        id=p.id, image_index=p.image_index, brand_name=p.brand_name, generic_name=p.generic_name,
        strength=p.strength, dosage_form=p.dosage_form, batch_no=p.batch_no, exp_raw=p.exp_raw,
        mfg_raw=raw.get("mfg_raw"), reg_no=p.reg_no, manufacturer=raw.get("manufacturer"),
        has_2d_barcode=p.has_2d_barcode, legibility=p.legibility, confidence=p.confidence,
        alert_status=p.alert_status, alert=alert, alert_note=p.alert_note,
        expiry_status=p.expiry_status, exp_date=p.exp_date, expiry_note=p.expiry_note,
    )


def _clear_compare(check: Check) -> None:
    check.overall = check.urdu_summary = check.compare_json = None
    if check.status == "compared":
        check.status = "rx_confirmed"


def line_out(r: RxLineRow) -> LineOut:
    return LineOut.model_validate(r, from_attributes=True)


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
    return save_pack_scan(db, check, result, len(imgs))


def _missing_photo_items(scan: PackScan, n_images: int) -> list[PackItem]:
    """One "nothing could be read" item for every photo the reading returned no pack for. A pack photo must
    never disappear silently: it shows as a row with an unreadable name, batch and expiry (decision 8)."""
    have = {item.image_index for item in scan.items}
    missing = [i for i in range(n_images) if i not in have]
    if missing:
        log.warning("pack reading returned nothing for photo(s) %s of %d: shown as unreadable packs",
                    [i + 1 for i in missing], n_images)
    return [PackItem(has_2d_barcode=False, legibility="unreadable", confidence=0.0, image_index=i) for i in missing]


def save_pack_scan(db: Session, check: Check, result, n_images: int) -> PacksResponse:
    """Python decides each pack's alert and expiry status from what Gemini read, and saves the packs: at least
    one per photo. Shared by POST /checks/{id}/packs and the chat assistant's photo upload."""
    scan = result.scan
    filler = _missing_photo_items(scan, n_images)
    unread = {item.image_index for item in filler}

    refs = [
        AlertBatchRef(alert_id=b.alert_id, batch_norm=b.batch_norm, product_name=name, batch_no=b.batch_no,
                      generic_name=generic)
        for b, name, generic in db.execute(select(AlertBatch, Alert.product_name, Alert.generic_name).join(Alert))
    ]
    today = date.today()

    _clear_compare(check)  # new packs: an earlier compare no longer applies
    db.execute(delete(Pack).where(Pack.check_id == check.id))  # each upload replaces the packs
    db.expire(check, ["packs"])
    rows = []
    for item in [*scan.items, *filler]:
        if item.image_index in unread:
            status, alert_id = "UNREADABLE", None
            note = (f"Nothing could be read from photo {item.image_index + 1}, so the batch was not checked. "
                    "Retake the photo.")
        elif batch_norm(item.batch_no) is None or item.legibility == "unreadable":
            # Decision 8, per pack: only a pack whose batch is empty, or that the reading itself flagged
            # unreadable, goes unchecked. image_issue is one flag for the whole upload (often one bad photo
            # among several), so it never blocks the DRAP check of a pack whose batch was read.
            status, alert_id = "UNREADABLE", None
            if scan.image_issue != "none":
                note = (f"No batch number could be read, and a photo looks "
                        f"{_ISSUE_WORDS.get(scan.image_issue, 'unclear')}, so the batch was not checked. "
                        "Retake the photo.")
            elif batch_norm(item.batch_no) is None:
                note = "No batch number could be read from the photo, so it was not checked."
            else:
                note = "The reading marked this pack as unreadable, so the batch was not checked. Retake the photo."
        else:  # a batch was read: always checked against the DRAP alerts (check_batch applies its own confidence rule)
            r = check_batch(item.batch_no, item.confidence, item.brand_name, refs, item.generic_name)
            status, alert_id, note = r.status, r.alert_id, r.note
        exp = check_expiry(item.exp_raw, item.mfg_raw, today)
        rows.append(Pack(
            check_id=check.id, image_index=item.image_index, brand_name=item.brand_name,
            generic_name=item.generic_name, strength=item.strength, dosage_form=item.dosage_form,
            batch_no=item.batch_no, batch_norm=batch_norm(item.batch_no), exp_raw=item.exp_raw,
            exp_date=exp.exp_date, reg_no=item.reg_no, has_2d_barcode=item.has_2d_barcode,
            legibility=item.legibility, confidence=item.confidence, alert_status=status, alert_id=alert_id,
            alert_note=note, expiry_status=exp.status, expiry_note=exp.note, raw_json=item.model_dump(),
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
        lines=[line_out(line) for line in c.lines],
        packs=[pack_out(p) for p in c.packs],
        compare=c.compare_json,
    )


@router.post("/checks/{check_id}/prescription", response_model=PrescriptionResponse)
def upload_prescription(check_id: int, image: list[UploadFile] | None = File(None), db: Session = Depends(get_db)):
    """Gemini reads the prescription; the lines are saved as a draft for the user to confirm (SPEC 9)."""
    check = get_check(db, check_id)
    if check.status == "compared":
        raise api_error(422, "validation", "This check was already compared. Start a new check for a new prescription.")
    [(data, mime)] = read_images(image, 1, 1)
    result = extract_prescription(data, mime)  # GeminiError is turned into an error response by main.py
    scan = result.scan
    if result.model_id:
        check.model_id = result.model_id
    check.latency_ms = result.latency_ms
    if scan.image_issue != "none":
        db.commit()  # RETAKE (workflow 04): unclear photo, no draft saved
        return PrescriptionResponse(lines=[], image_issue=scan.image_issue, cached=result.cached)

    db.execute(delete(RxLineRow).where(RxLineRow.check_id == check.id))  # re-posting replaces the draft
    db.expire(check, ["lines"])
    rows = [
        RxLineRow(check_id=check.id, line_no=ln.line_no, drug_text=ln.drug_text, strength=ln.strength,
                  dosage_form=ln.dosage_form, frequency_raw=ln.frequency_raw, duration_raw=ln.duration_raw,
                  notes=ln.notes, legibility=ln.legibility, confidence=ln.confidence,
                  confirmed=False, edited=False, raw_json=ln.model_dump())
        for ln in scan.lines
    ]
    db.add_all(rows)
    check.status = "rx_draft"
    db.commit()
    rows.sort(key=lambda r: (r.line_no, r.id))
    return PrescriptionResponse(lines=[line_out(r) for r in rows], image_issue="none", cached=result.cached)


@router.put("/checks/{check_id}/prescription", response_model=LinesResponse)
def confirm_prescription(check_id: int, body: PrescriptionPut, db: Session = Depends(get_db)):
    """The user's confirmed (and maybe edited) lines. Edits existing lines only (decision 9)."""
    check = get_check(db, check_id)
    rows = {r.id: r for r in check.lines}
    if not rows:
        raise api_error(422, "validation", "Upload a prescription before confirming it.")
    ids = [ln.id for ln in body.lines]
    if len(ids) != len(set(ids)) or set(ids) != set(rows):
        raise api_error(422, "validation", "Send every prescription line exactly once, with its id.")
    for edit in body.lines:
        if not edit.drug_text and rows[edit.id].legibility != "unreadable":
            raise api_error(422, "validation", f"Line {rows[edit.id].line_no} needs a medicine name.")
    for edit in body.lines:
        r = rows[edit.id]
        read = r.raw_json or {}
        for field in EDITABLE:
            setattr(r, field, getattr(edit, field))
        r.drug_text = r.drug_text or ""  # an unreadable name stays empty: the user is never pushed to guess
        r.edited = any((getattr(edit, f) or None) != (read.get(f) or None) for f in EDITABLE)  # vs. what Gemini read
        r.confirmed = True
    _clear_compare(check)
    check.status = "rx_confirmed"
    db.commit()
    return LinesResponse(lines=[line_out(r) for r in sorted(rows.values(), key=lambda r: (r.line_no, r.id))])


@router.post("/checks/{check_id}/compare", response_model=CompareOut)
def compare_check(check_id: int, db: Session = Depends(get_db)):
    """Python compares the confirmed lines with the packs and builds the schedule (SPEC 8.4-8.9). No AI."""
    check = get_check(db, check_id)
    if check.status not in ("rx_confirmed", "compared"):
        raise api_error(422, "validation", "Confirm the prescription lines (\"Looks right\") before comparing.")
    lines = [ln for ln in check.lines if ln.confirmed]
    packs = {p.id: p for p in check.packs}
    pack_ins = {p.id: cmp.PackIn(p.id, p.image_index, p.brand_name, p.generic_name, p.strength, p.alert_status,
                                 p.expiry_status) for p in packs.values()}
    result = cmp.compare(
        [cmp.LineIn(ln.id, ln.line_no, ln.drug_text, ln.strength, ln.legibility, ln.edited, ln.confidence)
         for ln in lines],
        list(pack_ins.values()),
    )
    line_by_id = {ln.id: ln for ln in lines}
    out, summary_lines = [], []
    for r in result.results:
        ln, pack = line_by_id[r.line_id], packs.get(r.pack_id)
        s_ur, s_en = schedule_ur.line_schedule(
            ln.frequency_raw, ln.duration_raw,
            strength_differs=r.status == "STRENGTH_DIFFERS",
            alert_no=pack.alert.alert_no if pack and pack.alert_status == "ALERT_MATCH" and pack.alert else None,
            expired=bool(pack and pack.expiry_status == "EXPIRED"),
            notes=ln.notes,
        )
        out.append(CompareLineOut(line_id=r.line_id, pack_id=r.pack_id, status=r.status, name_score=r.name_score,
                                  reason=r.reason, schedule_ur=s_ur, schedule_en=s_en))
        summary_lines.append((ln.drug_text, s_ur, s_en))
    urdu_summary, english_summary = schedule_ur.summaries(result.overall, summary_lines)
    response = CompareOut(
        results=out,
        extra_packs=[ExtraPackOut(pack_id=i, status="NOT_ON_PRESCRIPTION", reason=cmp.extra_pack_reason(pack_ins[i]))
                     for i in result.extra_pack_ids],
        overall=result.overall, urdu_summary=urdu_summary, english_summary=english_summary,
    )
    check.overall, check.urdu_summary = result.overall, urdu_summary
    check.compare_json = response.model_dump()
    check.status = "compared"
    db.commit()
    return response


@router.post("/checks/{check_id}/speak", responses={200: {"content": {"audio/wav": {}}}})
def speak_check(check_id: int, db: Session = Depends(get_db)):
    """Gemini TTS speaks the Urdu schedule only (SPEC 7.6). Any failure: 501 + the Urdu text, shown as text."""
    check = get_check(db, check_id)
    if check.status != "compared" or not check.compare_json:
        raise api_error(422, "validation", "Compare the prescription with the packs before playing audio.")
    text = tts.speech_text(check.compare_json, {ln.id: ln.drug_text for ln in check.lines})
    try:
        wav = tts.speak_urdu(text)
    except tts.TTSUnavailable:
        return JSONResponse(status_code=501, content={
            "error": "tts_unavailable", "detail": "Audio is not available. Showing text only.",
            "text": check.urdu_summary or text})
    return Response(content=wav, media_type="audio/wav")
