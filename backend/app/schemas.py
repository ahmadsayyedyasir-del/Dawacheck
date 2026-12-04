"""Gemini schemas (SPEC 7.2) and API request/response models (SPEC 9)."""
from datetime import date
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from app.services.matcher import batch_norm

Legibility = Literal["clear", "partial", "unreadable"]
ImageIssue = Literal["none", "blur", "glare", "cropped", "not_medicine"]
Classification = Literal["falsified", "substandard", "unregistered", "recall"]
AlertStatus = Literal["ALERT_MATCH", "POSSIBLE_MATCH", "NO_ALERT_FOUND", "UNREADABLE"]
ExpiryStatus = Literal["EXPIRED", "EXPIRES_SOON", "OK", "UNKNOWN"]


# ---------- Gemini schemas (7.2) ----------

class PackItem(BaseModel):
    brand_name: str | None = None
    generic_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    batch_no: str | None = None
    exp_raw: str | None = Field(None, description="Expiry text copied exactly as printed")
    mfg_raw: str | None = Field(None, description="Manufacturing date text copied exactly as printed")
    reg_no: str | None = None
    manufacturer: str | None = None
    has_2d_barcode: bool
    legibility: Legibility
    confidence: float = Field(ge=0, le=1)
    image_index: int = Field(ge=0, description="0-based index of the photo this pack is in")


class PackScan(BaseModel):
    items: list[PackItem]
    image_issue: ImageIssue
    retake_advice: str | None = None


class RxLine(BaseModel):
    line_no: int
    drug_text: str
    strength: str | None = None
    dosage_form: str | None = None
    frequency_raw: str | None = None
    duration_raw: str | None = None
    notes: str | None = None
    legibility: Legibility
    confidence: float = Field(ge=0, le=1)


class RxScan(BaseModel):
    lines: list[RxLine]
    image_issue: ImageIssue


# ---------- API models (9) ----------

class AlertRef(BaseModel):
    alert_no: str
    classification: str
    source_url: str
    product_name: str
    reason: str
    alert_date: date | None = None


class PackOut(BaseModel):
    id: int
    image_index: int
    brand_name: str | None
    generic_name: str | None
    strength: str | None
    dosage_form: str | None
    batch_no: str | None
    exp_raw: str | None
    mfg_raw: str | None
    reg_no: str | None
    manufacturer: str | None
    has_2d_barcode: bool
    legibility: str
    confidence: float
    alert_status: str
    alert: AlertRef | None
    alert_note: str | None = None
    expiry_status: str
    exp_date: date | None
    expiry_note: str | None = None


class PacksResponse(BaseModel):
    packs: list[PackOut]
    image_issue: ImageIssue
    retake_advice: str | None
    cached: bool


class LineOut(BaseModel):
    id: int
    line_no: int
    drug_text: str
    strength: str | None
    dosage_form: str | None
    frequency_raw: str | None
    duration_raw: str | None
    notes: str | None
    legibility: str
    confidence: float
    confirmed: bool
    edited: bool


class PrescriptionResponse(BaseModel):
    lines: list[LineOut]
    image_issue: ImageIssue
    cached: bool


class LineEdit(BaseModel):
    id: int
    drug_text: str = Field(min_length=1)
    strength: str | None = None
    frequency_raw: str | None = None
    duration_raw: str | None = None
    notes: str | None = None  # instructions such as "after meals", as written

    @field_validator("drug_text", "strength", "frequency_raw", "duration_raw", "notes", mode="before")
    @classmethod
    def _strip(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v  # "" means empty


class PrescriptionPut(BaseModel):
    lines: list[LineEdit]


class LinesResponse(BaseModel):
    lines: list[LineOut]


class CompareLineOut(BaseModel):
    line_id: int
    pack_id: int | None
    status: str
    name_score: float
    reason: str = ""
    schedule_ur: str
    schedule_en: str


class ExtraPackOut(BaseModel):
    pack_id: int
    status: Literal["NOT_ON_PRESCRIPTION"]
    reason: str = ""


class CompareOut(BaseModel):
    results: list[CompareLineOut]
    extra_packs: list[ExtraPackOut]
    overall: Literal["RED", "AMBER", "GREY"]
    urdu_summary: str
    english_summary: str


class CheckCreated(BaseModel):
    check_id: int


class CheckOut(BaseModel):
    check_id: int
    created_at: str
    status: str
    overall: str | None
    model_id: str | None
    urdu_summary: str | None
    lines: list[LineOut]
    packs: list[PackOut]
    compare: dict | None


class HealthOut(BaseModel):
    db: Literal["ok", "error"]
    gemini_key_set: bool
    model: str
    demo_cache: bool


DRAP_HOSTS = {"dra.gov.pk", "www.dra.gov.pk"}


def is_drap_url(url: str) -> bool:
    u = urlparse(url.strip())
    return u.scheme in ("http", "https") and (u.hostname or "").lower() in DRAP_HOSTS


class AlertIn(BaseModel):
    """One DRAP alert (one product). Used by the seed file, the import file, POST /alerts and POST /alerts/import."""
    alert_no: str = Field(min_length=1)
    alert_date: date | None = None
    product_name: str = Field(min_length=1)
    generic_name: str | None = None
    manufacturer: str | None = None
    classification: Classification
    reason: str = Field(min_length=1)
    source_url: str = Field(min_length=1, description="The DRAP page this alert was copied from (dra.gov.pk)")
    verified_on: date | None = Field(None, description="When a person last checked this record against source_url")
    batch_nos: list[str] = Field(min_length=1)

    @field_validator("alert_no", "product_name", "reason", "source_url", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("generic_name", "manufacturer", mode="before")
    @classmethod
    def _strip_optional(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("source_url")
    @classmethod
    def _drap_only(cls, v: str) -> str:
        if not is_drap_url(v):
            raise ValueError("source_url must be a page on dra.gov.pk, so every alert can be checked at its source")
        return v

    @field_validator("batch_nos")
    @classmethod
    def _batches_normalise(cls, v: list[str]) -> list[str]:
        v = [b.strip() for b in v]
        for b in v:
            if batch_norm(b) is None:
                raise ValueError(f"batch number {b!r} has no letters or digits")
        if len({batch_norm(b) for b in v}) != len(v):
            raise ValueError("the same batch number is listed twice")
        return v


class AlertOut(BaseModel):
    id: int
    alert_no: str
    alert_date: date | None
    product_name: str
    generic_name: str | None
    manufacturer: str | None
    classification: str
    reason: str
    source_url: str
    verified_on: date | None
    source: str
    batch_nos: list[str]


class AlertsResponse(BaseModel):
    alerts: list[AlertOut]
    count: int
    last_verified: date | None   # newest verified_on: how fresh the saved alert data is


class AlertsImport(BaseModel):
    alerts: list[AlertIn] = Field(min_length=1)


class ImportReport(BaseModel):
    added: int
    updated: int
    unchanged: int
    alerts: list[AlertOut]


class DrapNotice(BaseModel):
    """One item of DRAP's official product-recall RSS feed. Never contains batch numbers (the feed has none)."""
    alert_no: str | None
    title: str
    link: str
    published: str | None
    in_database: bool
    review_note: str | None = None  # why a person has not saved it yet (from seed/alerts.json "_pending_review")


class DrapUpdatesOut(BaseModel):
    feed_url: str
    checked_at: str
    notices: list[DrapNotice]
    missing_count: int
    note: str
