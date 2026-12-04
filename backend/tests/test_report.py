from app.services.report import REASONS, pack_status
import pytest
from fastapi.testclient import TestClient

from app import db as dbmod
from app.main import app
from app.models import Check, Pack, RxLineRow


def test_alert_match_is_red():
    colour, reasons = pack_status("ALERT_MATCH", "OK", "MATCHES_READING")
    assert colour == "RED"
    assert any("DRAP alert" in r for r in reasons)


def test_expired_is_red():
    colour, reasons = pack_status("NO_ALERT_FOUND", "EXPIRED", "MATCHES_READING")
    assert colour == "RED"
    assert "The expiry date has passed." in reasons


def test_strength_differs_is_red():
    colour, _ = pack_status("NO_ALERT_FOUND", "OK", "STRENGTH_DIFFERS")
    assert colour == "RED"


def test_unreadable_batch_is_amber():
    colour, _ = pack_status("UNREADABLE", "OK", "MATCHES_READING")
    assert colour == "AMBER"


def test_pack_not_on_prescription_is_amber():
    colour, reasons = pack_status("NO_ALERT_FOUND", "OK", "NOT_ON_PRESCRIPTION")
    assert colour == "AMBER"
    assert "This pack is not on the prescription." in reasons


def test_nothing_found_is_grey_with_confirm_message():
    colour, reasons = pack_status("NO_ALERT_FOUND", "OK", "MATCHES_READING")
    assert colour == "GREY"
    assert "Confirm with your pharmacist" in reasons[0]


def test_reasons_never_use_the_word_safe():
    for text in REASONS.values():
        assert "safe" not in text.lower()
        

@pytest.fixture
def client(tmp_path):
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    with TestClient(app) as c:
        yield c
    dbmod.engine.dispose()


def make_check(status="compared"):
    """A fake check straight in the database. raw_json holds a name that must never reach the page."""
    with dbmod.SessionLocal() as db:
        check = Check(status=status)
        db.add(check)
        db.flush()
        shared = dict(check_id=check.id, legibility="clear", confidence=0.9, raw_json={"patient_name": "Ali Khan"})
        line = RxLineRow(line_no=1, drug_text="Panadol", strength="500mg", frequency_raw="1+0+1",
                         duration_raw="5 days", confirmed=True, **shared)
        draft = RxLineRow(line_no=2, drug_text="Unconfirmed Drug", confirmed=False, **shared)
        pack = Pack(image_index=0, brand_name="Panadol", strength="500mg", batch_no="PX2611", exp_raw="03/2020",
                    alert_status="NO_ALERT_FOUND", expiry_status="EXPIRED", **shared)
        db.add_all([line, draft, pack])
        db.flush()
        check_id = check.id
        if status == "compared":
            check.overall = "RED"
            check.urdu_summary = "صبح اور رات ایک ایک گولی"
            check.compare_json = {
                "results": [{"line_id": line.id, "pack_id": pack.id, "status": "MATCHES_READING",
                             "name_score": 1.0, "schedule_ur": "x", "schedule_en": "y"}],
                "extra_packs": [], "overall": "RED",
                "urdu_summary": "صبح اور رات ایک ایک گولی", "english_summary": "z",
            }
        db.commit()
    return check_id


def test_report_returns_html_page(client):
    r = client.get(f"/api/checks/{make_check()}/report")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Panadol" in r.text
    assert "The expiry date has passed." in r.text
    assert "یہ ایپ طبی مشورہ نہیں ہے" in r.text


def test_report_only_has_confirmed_lines(client):
    html = client.get(f"/api/checks/{make_check()}/report").text
    assert "Unconfirmed Drug" not in html


def test_report_has_no_name_and_never_says_safe(client):
    html = client.get(f"/api/checks/{make_check()}/report").text
    assert "Ali Khan" not in html
    assert "safe" not in html.lower()


def test_report_for_missing_check_is_404(client):
    assert client.get("/api/checks/9999/report").status_code == 404


def test_report_before_compare_is_422(client):
    r = client.get(f"/api/checks/{make_check(status='rx_confirmed')}/report")
    assert r.status_code == 422
    assert "comparison" in r.json()["detail"]