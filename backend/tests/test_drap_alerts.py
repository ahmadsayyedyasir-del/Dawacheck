"""DRAP alert ingestion: seed sync, import, duplicates, delete, migration and the RSS update check (no network)."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app import db as dbmod
from app.config import SEED_ALERTS
from app.main import app, init_db
from app.services import drap_feed

DRAP = "https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/"
NEW = dict(alert_no="71", product_name="Testmed 10mg Tablet", classification="substandard", reason="Substandard: test.",
           source_url=DRAP + "71-test/", verified_on="2026-12-04", batch_nos=["TM-001", "TM002"])

FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Product Recalls</title>
<item><title>71. Recall Alert: Substandard Testmed</title><link>https://www.dra.gov.pk/x/71/</link>
<pubDate>Fri, 04 Dec 2026 06:34:42 +0000</pubDate></item>
<item><title>68. Recall Alert: Substandard Biowin 50mL injection</title><link>https://www.dra.gov.pk/x/68/</link></item>
<item><title>59. Rapid Alert: Sandostatin</title><link>https://www.dra.gov.pk/x/59/</link></item>
<item><title>Notice without a number</title><link>https://www.dra.gov.pk/x/n/</link></item>
</channel></rss>"""


@pytest.fixture
def client(tmp_path):
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    with TestClient(app) as c:
        yield c
    dbmod.engine.dispose()


def _seed_count():
    return len(json.loads(SEED_ALERTS.read_text(encoding="utf-8"))["alerts"])


def test_listing_has_source_verification_and_freshness(client):
    body = client.get("/api/alerts").json()
    assert body["count"] == len(body["alerts"]) == _seed_count()
    assert body["last_verified"] == "2026-12-04"
    assert all(a["source"] == "seed" and a["verified_on"] for a in body["alerts"])
    assert all(a["source_url"].startswith("https://www.dra.gov.pk/") for a in body["alerts"])


def test_new_alerts_67_69_70_are_seeded(client):
    alerts = client.get("/api/alerts").json()["alerts"]
    batches = {b: a["alert_no"] for a in alerts for b in a["batch_nos"]}
    assert batches["JB3A"] == "70" and batches["G02RBQ"] == "70"
    assert batches["155964"] == "69" and batches["26E050"] == "69" and batches["042"] == "69"
    # Ferris: DRAP prints "26G041<br>25M032" (two batches); an earlier seed glued them into one
    assert all(batches[b] == "67" for b in ["8177", "8182", "8183", "8184", "8179", "8178", "26G041", "25M032"])
    assert "26G04125M032" not in batches
    assert "68" not in {a["alert_no"] for a in alerts}  # corrupted batch on DRAP's page: pending, never guessed


def test_restart_is_idempotent_and_keeps_manual_alerts(client):
    assert client.post("/api/alerts", json=NEW).status_code == 200
    init_db()  # a second startup
    init_db()
    body = client.get("/api/alerts").json()
    assert body["count"] == _seed_count() + 1
    assert [a for a in body["alerts"] if a["alert_no"] == "71"][0]["source"] == "manual"


def test_duplicate_alert_is_409(client):
    assert client.post("/api/alerts", json=NEW).status_code == 200
    r = client.post("/api/alerts", json={**NEW, "product_name": "  testmed 10MG tablet "})
    assert r.status_code == 409 and r.json()["error"] == "duplicate"


def test_alert_validation(client):
    for bad in ({"source_url": "https://example.org/71"}, {"source_url": "ftp://dra.gov.pk/x"},
                {"batch_nos": []}, {"batch_nos": ["--"]}, {"batch_nos": ["AB-1", "ab1"]}, {"classification": "x"}):
        r = client.post("/api/alerts", json={**NEW, **bad})
        assert r.status_code == 422 and r.json()["error"] == "validation", bad


def test_import_adds_then_updates_then_unchanged(client):
    r = client.post("/api/alerts/import", json={"alerts": [NEW]})
    assert r.status_code == 200 and (r.json()["added"], r.json()["updated"]) == (1, 0)
    r = client.post("/api/alerts/import", json={"alerts": [{**NEW, "batch_nos": ["TM-001", "TM002", "TM003"]}]})
    assert r.json()["updated"] == 1 and r.json()["alerts"][0]["batch_nos"] == ["TM-001", "TM002", "TM003"]
    r = client.post("/api/alerts/import", json={"alerts": [{**NEW, "batch_nos": ["TM-001", "TM002", "TM003"]}]})
    assert r.json()["unchanged"] == 1
    assert client.post("/api/alerts/import", json={"alerts": []}).status_code == 422


def test_imported_batch_is_matched_in_a_check(client, monkeypatch):
    from app.routers import checks as checks_router
    from app.schemas import PackItem, PackScan
    from app.services.extract import PackExtraction
    client.post("/api/alerts/import", json={"alerts": [NEW]})
    item = PackItem(brand_name="Testmed", strength="10mg", batch_no="Batch No: TM 002", exp_raw="12/2027",
                    has_2d_barcode=False, legibility="clear", confidence=0.9, image_index=0)
    monkeypatch.setattr(checks_router, "extract_packs",
                        lambda imgs: PackExtraction(PackScan(items=[item], image_issue="none"), False, "m", 1))
    cid = client.post("/api/checks").json()["check_id"]
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    [p] = client.post(f"/api/checks/{cid}/packs", files=[("images", ("a.png", png, "image/png"))]).json()["packs"]
    assert p["alert_status"] == "ALERT_MATCH"
    assert p["alert"]["alert_no"] == "71" and p["alert"]["source_url"] == NEW["source_url"]
    assert "TM002" in p["alert_note"]


def test_delete_manual_alert_but_not_seed(client):
    created = client.post("/api/alerts", json=NEW).json()
    seed_id = client.get("/api/alerts").json()["alerts"][0]["id"]
    r = client.delete(f"/api/alerts/{seed_id}")
    assert r.status_code == 422 and "seed/alerts.json" in r.json()["detail"]
    assert client.delete(f"/api/alerts/{created['id']}").json() == {"deleted": created["id"]}
    assert client.delete(f"/api/alerts/{created['id']}").status_code == 404


def test_old_database_gets_new_columns(tmp_path):
    """A database made before this change (no verified_on/source/notes columns) is upgraded in place."""
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("CREATE TABLE alerts (id INTEGER PRIMARY KEY, alert_no VARCHAR, alert_date DATE, "
                       "product_name VARCHAR, generic_name VARCHAR, manufacturer VARCHAR, classification VARCHAR, "
                       "reason TEXT, source_url VARCHAR, created_at DATETIME)"))
        c.execute(text("INSERT INTO alerts (alert_no, product_name, classification, reason, source_url) "
                       "VALUES ('59', 'Sandostatin LAR 20mg Injection', 'falsified', 'old', 'https://www.dra.gov.pk/')"))
    eng.dispose()
    dbmod.init_engine(url)
    try:
        init_db()
        cols = {c["name"] for c in inspect(dbmod.engine).get_columns("alerts")}
        assert {"verified_on", "source", "updated_at"} <= cols
        with TestClient(app) as c:
            body = c.get("/api/alerts").json()
        assert body["count"] == _seed_count()  # old row 59 updated from the seed, not duplicated
        a59 = [a for a in body["alerts"] if a["alert_no"] == "59"][0]
        assert a59["reason"] != "old" and a59["batch_nos"] == ["380531"]
    finally:
        dbmod.engine.dispose()


def test_parse_feed():
    items = drap_feed.parse_feed(FEED)
    assert [i.alert_no for i in items] == ["71", "68", "59", None]
    assert items[0].published.startswith("Fri, 04 Dec 2026")


@pytest.mark.parametrize("bad", [b"not xml", b"<html><body/></html>",
                                 b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "x">]><rss><channel/></rss>'])
def test_parse_feed_rejects_bad_input(bad):
    with pytest.raises(drap_feed.FeedError):
        drap_feed.parse_feed(bad)


def test_drap_updates_lists_missing_notices(client, monkeypatch):
    monkeypatch.setattr(drap_feed, "fetch_feed", lambda: FEED)
    body = client.get("/api/alerts/drap-updates").json()
    by_no = {n["alert_no"]: n for n in body["notices"]}
    assert by_no["59"]["in_database"] is True
    assert by_no["71"]["in_database"] is False and by_no["68"]["in_database"] is False
    assert "corrupted" in by_no["68"]["review_note"]  # pending review note from the seed file
    assert body["missing_count"] == 3  # 71, 68 and the notice without a number
    assert client.get("/api/alerts").json()["count"] == _seed_count()  # the check never writes alerts


def test_drap_updates_offline_is_clear_error(client, monkeypatch):
    def offline():
        raise drap_feed.FeedError("Can't reach dra.gov.pk. Check the internet connection.")
    monkeypatch.setattr(drap_feed, "fetch_feed", offline)
    r = client.get("/api/alerts/drap-updates")
    assert r.status_code == 502 and r.json()["error"] == "drap_unreachable"
