"""SQLAlchemy tables (SPEC section 6). Portable column types only."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_no: Mapped[str] = mapped_column(String)
    alert_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    product_name: Mapped[str] = mapped_column(String)
    generic_name: Mapped[str | None] = mapped_column(String, nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String, nullable=True)
    classification: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String)
    # When a person last checked this record against the DRAP page, and where the record came from:
    # "seed" (backend/seed/alerts.json), "import" (scripts/import_alerts.py or POST /alerts/import) or "manual" (form).
    verified_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str | None] = mapped_column(String, nullable=True, default="manual")
    # Set when the alert was approved from a discovered DRAP notice ("drap_review"): the record it came from.
    discovery_id: Mapped[int | None] = mapped_column(ForeignKey("drap_discoveries.id", ondelete="SET NULL"),
                                                     nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utcnow, onupdate=utcnow)
    batches: Mapped[list["AlertBatch"]] = relationship(
        back_populates="alert", cascade="all, delete-orphan", order_by="AlertBatch.id"
    )


class AlertBatch(Base):
    __tablename__ = "alert_batches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"))
    batch_no: Mapped[str] = mapped_column(String)
    batch_norm: Mapped[str] = mapped_column(String, index=True)
    alert: Mapped[Alert] = relationship(back_populates="batches")


class Check(Base):
    __tablename__ = "checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    status: Mapped[str] = mapped_column(String, default="new")
    model_id: Mapped[str | None] = mapped_column(String, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    overall: Mapped[str | None] = mapped_column(String, nullable=True)
    urdu_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    compare_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    packs: Mapped[list["Pack"]] = relationship(cascade="all, delete-orphan", order_by="Pack.image_index, Pack.id")
    lines: Mapped[list["RxLineRow"]] = relationship(cascade="all, delete-orphan", order_by="RxLineRow.line_no")


class Pack(Base):
    __tablename__ = "packs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    check_id: Mapped[int] = mapped_column(ForeignKey("checks.id"))
    image_index: Mapped[int] = mapped_column(Integer)
    brand_name: Mapped[str | None] = mapped_column(String, nullable=True)
    generic_name: Mapped[str | None] = mapped_column(String, nullable=True)
    strength: Mapped[str | None] = mapped_column(String, nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String, nullable=True)
    batch_no: Mapped[str | None] = mapped_column(String, nullable=True)
    batch_norm: Mapped[str | None] = mapped_column(String, nullable=True)
    exp_raw: Mapped[str | None] = mapped_column(String, nullable=True)
    exp_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reg_no: Mapped[str | None] = mapped_column(String, nullable=True)
    has_2d_barcode: Mapped[bool] = mapped_column(Boolean, default=False)
    legibility: Mapped[str] = mapped_column(String)
    confidence: Mapped[float] = mapped_column(Float)
    alert_status: Mapped[str] = mapped_column(String)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    alert_note: Mapped[str | None] = mapped_column(Text, nullable=True)   # why Python gave that alert status
    expiry_status: Mapped[str] = mapped_column(String)
    expiry_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # why Python gave that expiry status
    raw_json: Mapped[dict] = mapped_column(JSON)
    alert: Mapped[Alert | None] = relationship()


class RxLineRow(Base):
    __tablename__ = "rx_lines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    check_id: Mapped[int] = mapped_column(ForeignKey("checks.id"))
    line_no: Mapped[int] = mapped_column(Integer)
    drug_text: Mapped[str] = mapped_column(String)
    strength: Mapped[str | None] = mapped_column(String, nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String, nullable=True)
    frequency_raw: Mapped[str | None] = mapped_column(String, nullable=True)
    duration_raw: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    legibility: Mapped[str] = mapped_column(String)
    confidence: Mapped[float] = mapped_column(Float)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_json: Mapped[dict] = mapped_column(JSON)


# ---------- DRAP discovery (found automatically, trusted only after a person approves) ----------

class DrapDiscovery(Base):
    """One notice found on dra.gov.pk. Its extracted batches are NOT used for matching: only approval copies
    them into `alerts`. One row per DRAP page (source_url is unique), so running discovery again never duplicates."""
    __tablename__ = "drap_discoveries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_url: Mapped[str] = mapped_column(String, unique=True, index=True)
    alert_no: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String)                  # recall | rapid_alert | safety | other
    published_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    action_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    drap_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    classification: Mapped[str | None] = mapped_column(String, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(String, nullable=True)
    found_via: Mapped[list] = mapped_column(JSON, default=list)  # ["rss", "recall_page", "all_updates", ...]
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    # complete | needs_review | no_batches | not_extracted
    extraction_status: Mapped[str] = mapped_column(String, default="not_extracted")
    extracted: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # {"products": [...], "issues": [...]}
    pdf_check: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # {"status", "batch_nos", "unreadable"}
    draft: Mapped[dict | None] = mapped_column(JSON, nullable=True)       # the reviewer's saved edits
    # pending | approved | rejected | deferred | already_saved | not_applicable
    review_status: Mapped[str] = mapped_column(String, default="pending", index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    changed_after_review: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    events: Mapped[list["DrapEvent"]] = relationship(order_by="DrapEvent.id", cascade="all, delete-orphan")


class DrapEvent(Base):
    """History: discovery, changes on DRAP, edits, approvals, rejections, imports and seed updates."""
    __tablename__ = "drap_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    discovery_id: Mapped[int | None] = mapped_column(ForeignKey("drap_discoveries.id", ondelete="CASCADE"),
                                                     nullable=True, index=True)
    alert_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # no FK: history outlives a deleted alert
    event: Mapped[str] = mapped_column(String)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class DrapRun(Base):
    """One press of "Check DRAP now" (or one CLI run): what was fetched and what was found."""
    __tablename__ = "drap_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String, default="running")   # running | ok | partial | failed
    requests_made: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    errors: Mapped[list | None] = mapped_column(JSON, nullable=True)
