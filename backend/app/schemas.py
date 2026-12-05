"""Gemini schemas (SPEC 7.2) and API request/response models (SPEC 9)."""
from datetime import date
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator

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
    verified_on: date | None = None   # when a person last checked this alert's batches against DRAP
    source: str | None = None         # seed | import | manual | drap_review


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
    drug_text: str | None = None  # empty is allowed only on a line read as unreadable (checked by the router)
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
    discovery_id: int | None = None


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


# ---------- DRAP discovery and human review ----------

ReviewStatus = Literal["pending", "approved", "rejected", "deferred", "already_saved", "not_applicable"]


def _batch_ok(b: str) -> str:
    b = b.strip()
    if not b:
        raise ValueError("empty batch number")
    if "�" in b or not b.isascii():
        raise ValueError(f"batch number {b!r} has a character that cannot be read; type it from the DRAP PDF")
    if batch_norm(b) is None:
        raise ValueError(f"batch number {b!r} has no letters or digits")
    return b


class SavedMatch(BaseModel):
    """The trusted alert already saved for this product of the same DRAP notice, if any."""
    alert_id: int
    product_name: str
    batch_nos: list[str]
    source: str
    verified_on: date | None
    same_batches: bool


class DiscoveryProduct(BaseModel):
    product_name: str = ""
    generic_name: str | None = None
    manufacturer: str | None = None
    classification: Classification = "recall"
    reason: str = ""
    batch_nos: list[str] = []
    unreadable_batches: list[str] = []
    issues: list[str] = []
    include: bool = True
    saved: SavedMatch | None = None


class PdfCheckOut(BaseModel):
    status: str
    batch_nos: list[str] = []
    unreadable: list[str] = []
    drap_ref: str | None = None
    detail: str = ""


class DrapEventOut(BaseModel):
    id: int
    at: str
    discovery_id: int | None
    alert_id: int | None
    event: str
    detail: dict | None


class DiscoveryOut(BaseModel):
    id: int
    source_url: str
    alert_no: str | None
    title: str
    kind: str
    published_on: date | None
    action_date: date | None
    drap_ref: str | None
    classification: str | None
    pdf_url: str | None
    found_via: list[str]
    discovered_at: str
    last_seen_at: str
    extraction_status: str
    issues: list[str]
    problem: str | None
    products: list[DiscoveryProduct]            # the reviewer's draft if saved, else what was extracted
    extracted_products: list[DiscoveryProduct]  # exactly what was read from DRAP
    has_draft: bool
    pdf_check: PdfCheckOut | None
    review_status: str
    reviewed_at: str | None
    review_note: str | None
    changed_after_review: bool
    approved_alert_ids: list[int]
    events: list[DrapEventOut] | None = None


class DrapRunOut(BaseModel):
    id: int
    started_at: str
    finished_at: str | None
    status: str
    requests_made: int
    summary: dict | None
    errors: list | None


class DiscoveriesOut(BaseModel):
    discoveries: list[DiscoveryOut]
    counts: dict[str, int]       # by review_status
    last_run: DrapRunOut | None


class ReviewProductIn(BaseModel):
    """One product as the reviewer approves it. Excluded products (include=false) are not checked."""
    product_name: str = ""
    generic_name: str | None = None
    manufacturer: str | None = None
    classification: Classification = "recall"
    reason: str = ""
    batch_nos: list[str] = []
    include: bool = True

    @field_validator("product_name", "reason", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _included_is_complete(self):
        if self.include:
            if not self.product_name:
                raise ValueError("product_name is required for an included product")
            if not self.batch_nos:
                raise ValueError(f"{self.product_name}: at least one batch number is required")
            self.batch_nos = [_batch_ok(b) for b in self.batch_nos]
        return self


class DraftIn(BaseModel):
    products: list[DiscoveryProduct] = Field(min_length=1)
    note: str | None = None


class ApproveIn(BaseModel):
    products: list[ReviewProductIn] = Field(min_length=1)
    source_checked: bool = False   # "I compared every batch with the DRAP page/PDF"
    note: str | None = None
    alert_no: str | None = None
    alert_date: date | None = None


class RejectIn(BaseModel):
    reason: str = Field(min_length=3)


class DeferIn(BaseModel):
    note: str | None = None


class DiscoverOut(BaseModel):
    run: DrapRunOut
    counts: dict[str, int]
