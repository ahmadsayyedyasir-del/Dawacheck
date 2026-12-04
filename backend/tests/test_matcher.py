import json

import pytest

from app.config import SEED_ALERTS
from app.services.matcher import AlertBatchRef, alert_status, batch_norm, confusable


@pytest.fixture
def seeded():
    """Alert batches exactly as the seed loader builds them (alert 59 = id 1, alert 53 = id 2)."""
    alerts = json.loads(SEED_ALERTS.read_text(encoding="utf-8"))["alerts"]
    return [
        AlertBatchRef(alert_id=i, batch_norm=batch_norm(b), product_name=a["product_name"])
        for i, a in enumerate(alerts, start=1)
        for b in a["batch_nos"]
    ]


def test_batch_norm():
    assert batch_norm("B.No. 380531") == "380531"
    assert batch_norm("Batch No: x3h-421 va") == "X3H421VA"
    assert batch_norm("LOT 12/34") == "1234"
    assert batch_norm("   ") is None
    assert batch_norm("B.No.") is None
    assert confusable("SOIL8Z") == "501182"


def test_exact_alert_match(seeded):
    assert alert_status("B.No. 380531", 0.9, "Sandostatin LAR", seeded) == ("ALERT_MATCH", 1)


def test_lookalike_is_possible_match(seeded):
    assert alert_status("38O531", 0.9, None, seeded) == ("POSSIBLE_MATCH", 1)


def test_similar_with_brand_overlap(seeded):
    assert alert_status("X3H421VB", 0.9, "Hexaxim", seeded) == ("POSSIBLE_MATCH", 2)
    assert alert_status("X3H421VB", 0.9, "Other", seeded) == ("NO_ALERT_FOUND", None)


def test_no_alert_found(seeded):
    assert alert_status("999999", 0.9, "Panadol", seeded) == ("NO_ALERT_FOUND", None)


def test_unreadable(seeded):
    assert alert_status(None, 0.9, "Panadol", seeded) == ("UNREADABLE", None)
    assert alert_status("380531", 0.59, "Sandostatin", seeded) == ("UNREADABLE", None)


# ---- B1: extra cases, expected values from SPEC 8.1-8.2 (alert 59 = id 1, batch 380531) ----

def test_b1_lot_prefix_exact_match(seeded):
    assert alert_status("LOT 380531", 0.9, "Sandostatin LAR", seeded) == ("ALERT_MATCH", 1)


def test_b1_bno_prefix_confusable_possible_match(seeded):
    assert alert_status("b.no 38O531", 0.9, "Sandostatin LAR", seeded) == ("POSSIBLE_MATCH", 1)


# ---- printed batch labels and explanations ----

from app.services.matcher import check_batch  # noqa: E402


@pytest.mark.parametrize("raw, norm", [
    ("B. No 380531", "380531"), ("Batch No.: LS032", "LS032"), ("BATCH NUMBER 294", "294"), ("Batch # 294", "294"),
    ("B/N AS-208", "AS208"), ("Lot No. 12", "12"), ("BCL32", "BCL32"), ("B.No.BCL32", "BCL32"), ("  ", None),
])
def test_batch_labels(raw, norm):
    assert batch_norm(raw) == norm  # a bare leading B is part of the batch (alert 62: BCL32)


def test_check_batch_explains_every_status(seeded):
    assert "exactly" in check_batch("380531", 0.9, None, seeded).note
    assert "look-alike" in check_batch("38O531", 0.9, None, seeded).note
    no = check_batch("999999", 0.9, "Panadol", seeded)
    assert no.status == "NO_ALERT_FOUND" and "does not mean the medicine is safe" in no.note
    assert "low confidence" in check_batch("380531", 0.3, None, seeded).note
    assert "No batch number" in check_batch(None, 0.9, None, seeded).note
