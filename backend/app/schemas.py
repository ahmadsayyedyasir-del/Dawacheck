"""Gemini schemas (SPEC 7.2) and API request/response models (SPEC 9)."""
from datetime import date
from typing import Literal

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
    expiry_status: str
    exp_date: date | None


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

    @field_validator("drug_text", "strength", "frequency_raw", "duration_raw", mode="before")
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
    schedule_ur: str
    schedule_en: str


class ExtraPackOut(BaseModel):
    pack_id: int
    status: Literal["NOT_ON_PRESCRIPTION"]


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


class AlertIn(BaseModel):
    alert_no: str = Field(min_length=1)
    alert_date: date | None = None
    product_name: str = Field(min_length=1)
    generic_name: str | None = None
    manufacturer: str | None = None
    classification: Classification
    reason: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    batch_nos: list[str] = Field(min_length=1)

    @field_validator("batch_nos")
    @classmethod
    def _batches_normalise(cls, v: list[str]) -> list[str]:
        for b in v:
            if batch_norm(b) is None:
                raise ValueError(f"batch number {b!r} has no letters or digits")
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
    batch_nos: list[str]


class AlertsResponse(BaseModel):
    alerts: list[AlertOut]
