"""Regression: 1 prescription + 4 pack photos must give 4 pack rows. Gemini mocked at the client (no network), so
the real extract_packs, save_pack_scan and compare run. A photo the reading skipped must still be a row."""
import json

import pytest

from app import config
from app.schemas import PackScan
from app.services import demo_cache, gemini_client

from .test_api import PNG, _fake_client, _item, _mock_rx, _rx, client  # noqa: F401 (client is a fixture)

PHOTOS = [PNG + bytes([i]) * 8 for i in range(4)]  # 4 different pack photos
LINES = [dict(line_no=1, drug_text="Omeprazole", strength="20mg", legibility="clear", confidence=0.95),
         dict(line_no=2, drug_text="Cipro", strength="500mg", legibility="clear", confidence=0.95)]
FOUR = [_item(brand_name="cran max", generic_name="Cranberry Natural Extract", strength="250 mg", batch_no="65120",
              exp_raw="09/28", image_index=0),
        _item(brand_name=None, generic_name=None, strength=None, batch_no="617", exp_raw="01-2029",
              legibility="partial", image_index=1),
        _item(brand_name="Omega", generic_name="Omeprazole", strength="20 mg", batch_no="250972", exp_raw="06/27",
              image_index=2),
        _item(brand_name="NO-SPA FORTE", generic_name="Drotaverine", strength="80mg", batch_no="AE028",
              exp_raw="JUL 2027", image_index=3)]


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", False)
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")


def _run(client, monkeypatch, items):  # noqa: F811
    """The UI flow: create, read prescription, confirm, all 4 packs in ONE request, compare, read back."""
    used = _fake_client(monkeypatch, [PackScan(items=items, image_issue="none").model_dump_json()])
    _mock_rx(monkeypatch, _rx(*LINES))
    check_id = client.post("/api/checks").json()["check_id"]
    lines = client.post(f"/api/checks/{check_id}/prescription",
                        files={"image": ("rx.png", PNG, "image/png")}).json()["lines"]
    body = [{k: ln[k] for k in ("id", "drug_text", "strength", "frequency_raw", "duration_raw", "notes")} for ln in lines]
    assert client.put(f"/api/checks/{check_id}/prescription", json={"lines": body}).status_code == 200
    r = client.post(f"/api/checks/{check_id}/packs",
                    files=[("images", (f"p{i}.png", b, "image/png")) for i, b in enumerate(PHOTOS)])
    assert r.status_code == 200, r.text
    compare = client.post(f"/api/checks/{check_id}/compare").json()
    check = client.get(f"/api/checks/{check_id}").json()
    return used, r.json(), compare, check


def _pack_rows(compare):
    """Pack ids shown on the result page: paired with a line, or a "Not on the prescription" row."""
    return [r["pack_id"] for r in compare["results"] if r["pack_id"]] + [x["pack_id"] for x in compare["extra_packs"]]


def test_four_packs_in_four_pack_rows_out(client, monkeypatch):  # noqa: F811
    used, packs, compare, check = _run(client, monkeypatch, FOUR)
    assert len(used) == 1  # one Gemini call for all 4 photos
    assert len(packs["packs"]) == 4 and len(check["packs"]) == 4
    assert [p["image_index"] for p in check["packs"]] == [0, 1, 2, 3]
    rows = _pack_rows(compare)
    assert sorted(rows) == sorted(p["id"] for p in check["packs"])  # every pack is a row, none twice
    omega = next(p for p in check["packs"] if p["brand_name"] == "Omega")
    assert any(r["pack_id"] == omega["id"] for r in compare["results"])
    assert len(compare["extra_packs"]) == 3
    assert all(x["status"] == "NOT_ON_PRESCRIPTION" for x in compare["extra_packs"])
    nameless = next(p for p in check["packs"] if p["image_index"] == 1)  # no readable name, batch 617
    assert nameless["brand_name"] is None and nameless["batch_no"] == "617" and nameless["id"] in rows


def test_a_photo_the_reading_skipped_is_still_a_row(client, monkeypatch, tmp_path):  # noqa: F811
    used, packs, compare, check = _run(client, monkeypatch, FOUR[:1])  # Gemini returned photo 1 only
    assert len(packs["packs"]) == 4 and len(check["packs"]) == 4
    filler = [p for p in check["packs"] if p["image_index"] in (1, 2, 3)]
    for p in filler:
        assert (p["brand_name"], p["batch_no"], p["exp_raw"]) == (None, None, None)  # nothing guessed
        assert (p["legibility"], p["alert_status"], p["expiry_status"]) == ("unreadable", "UNREADABLE", "UNKNOWN")
        assert f"photo {p['image_index'] + 1}" in p["alert_note"]
    assert sorted(_pack_rows(compare)) == sorted(p["id"] for p in check["packs"])
    assert {x["pack_id"] for x in compare["extra_packs"]} >= {p["id"] for p in filler}
    assert compare["overall"] == "AMBER"
    # The incomplete 4-photo reading is never saved for replay.
    assert demo_cache.read(demo_cache.cache_key("packs", PHOTOS)) is None


def test_complete_reading_is_still_cached(client, monkeypatch):  # noqa: F811
    _run(client, monkeypatch, FOUR)
    saved = demo_cache.read(demo_cache.cache_key("packs", PHOTOS))
    assert saved and len(saved["data"]["items"]) == 4
    assert json.loads(json.dumps(saved["data"]))["image_issue"] == "none"
