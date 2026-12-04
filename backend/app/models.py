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
