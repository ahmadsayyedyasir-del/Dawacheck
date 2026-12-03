"""API tests: temporary SQLite database, Gemini always mocked (no network)."""
import pytest
from fastapi.testclient import TestClient

from app import db as dbmod
from app.main import app
from app.routers import checks as checks_router
from app.schemas import PackItem, PackScan
from app.services import gemini_client
from app.services.extract import PackExtraction

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _item(**kw):
    base = dict(brand_name="Panadol", generic_name="paracetamol", strength="500mg", dosage_form="tablet",
                batch_no="PX2611", exp_raw="EXP 03/2027", has_2d_barcode=True, legibility="clear",
                confidence=0.93, image_index=0)
    return PackItem(**{**base, **kw})


@pytest.fixture
def client(tmp_path, monkeypatch):
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    with TestClient(app) as c:
        yield c
    dbmod.engine.dispose()


def _mock_extract(monkeypatch, scan: PackScan, cached=False):
    calls = []

    def fake(images):
        calls.append(images)
        return PackExtraction(scan, cached, "mock-model", 12)

    monkeypatch.setattr(checks_router, "extract_packs", fake)
    return calls


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] == "ok"
    assert set(body) == {"db", "gemini_key_set", "model", "demo_cache"}


def test_pack_upload_with_mocked_extractor(client, monkeypatch):
    scan = PackScan(items=[_item(), _item(brand_name="Sandostatin LAR", batch_no="B.No. 380531",
                                         exp_raw="MAR-25", image_index=1)], image_issue="none")
    calls = _mock_extract(monkeypatch, scan)
    check_id = client.post("/api/checks").json()["check_id"]
    files = [("images", ("a.png", PNG, "image/png")), ("images", ("b.png", PNG, "image/png"))]
    r = client.post(f"/api/checks/{check_id}/packs", files=files)
    assert r.status_code == 200, r.text
    packs = r.json()["packs"]
    assert len(calls[0]) == 2
    assert all("alert_status" in p for p in packs)
    assert packs[0]["alert_status"] == "NO_ALERT_FOUND" and packs[0]["alert"] is None
    assert packs[0]["exp_date"] == "2027-03-31"
    assert packs[1]["alert_status"] == "ALERT_MATCH"
    assert packs[1]["alert"]["alert_no"] == "59"
    assert packs[1]["expiry_status"] == "EXPIRED"

    got = client.get(f"/api/checks/{check_id}").json()
    assert got["model_id"] == "mock-model" and len(got["packs"]) == 2 and got["compare"] is None
    assert got["created_at"].endswith("Z")

    # a second upload replaces the packs
    client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))])
    assert len(client.get(f"/api/checks/{check_id}").json()["packs"]) == 2


def test_bad_photo_makes_packs_unreadable(client, monkeypatch):
    _mock_extract(monkeypatch, PackScan(items=[_item(batch_no="380531")], image_issue="glare",
                                        retake_advice="Tilt the pack."))
    check_id = client.post("/api/checks").json()["check_id"]
    body = client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))]).json()
    assert body["packs"][0]["alert_status"] == "UNREADABLE"
    assert body["retake_advice"] == "Tilt the pack."


def test_upload_errors(client, monkeypatch):
    _mock_extract(monkeypatch, PackScan(items=[], image_issue="none"))
    check_id = client.post("/api/checks").json()["check_id"]
    url = f"/api/checks/{check_id}/packs"
    assert client.post(url).json()["error"] == "bad_file"
    r = client.post(url, files=[("images", ("a.png", b"not an image", "image/png"))])
    assert r.status_code == 400 and r.json()["error"] == "bad_file"
    r = client.post(url, files=[("images", ("a.jpg", PNG, "image/jpeg"))])  # declared type != bytes
    assert r.status_code == 400
    r = client.post(url, files=[("images", (f"{i}.png", PNG, "image/png")) for i in range(5)])
    assert r.status_code == 400
    r = client.post("/api/checks/999/packs", files=[("images", ("a.png", PNG, "image/png"))])
    assert r.status_code == 404 and r.json() == {"error": "not_found", "detail": "Check 999 does not exist."}


def test_alerts(client):
    alerts = client.get("/api/alerts").json()["alerts"]
    assert [a["alert_no"] for a in alerts] == ["59", "53"]
    assert alerts[0]["batch_nos"] == ["380531"]
    new = dict(alert_no="60", product_name="Test 5mg", classification="recall", reason="r",
               source_url="https://example.org", batch_nos=["AB-12"])
    r = client.post("/api/alerts", json=new)
    assert r.status_code == 200 and r.json()["batch_nos"] == ["AB-12"]
    r = client.post("/api/alerts", json={**new, "classification": "fake"})
    assert r.status_code == 422 and r.json()["error"] == "validation"


# ---- gemini_client reliability with a fake SDK client ----

class _Resp:
    def __init__(self, text):
        self.text = text


def _fake_client(monkeypatch, outcomes):
    """outcomes: list of str (response text) or Exception, consumed in order; records models used."""
    used = []

    class Models:
        def generate_content(self, model, contents, config):
            used.append(model)
            o = outcomes.pop(0)
            if isinstance(o, Exception):
                raise o
            return _Resp(o)

    class Client:
        def __init__(self, api_key):
            self.models = Models()

    monkeypatch.setattr(gemini_client.genai, "Client", Client)
    monkeypatch.setattr(gemini_client, "_sleep", lambda s: None)
    s = gemini_client.get_settings()
    monkeypatch.setattr(s, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(s, "GEMINI_MODEL", "main")
    monkeypatch.setattr(s, "GEMINI_FALLBACK_MODEL", "fallback")
    return used


GOOD = PackScan(items=[_item()], image_issue="none").model_dump_json()


def test_gemini_429_then_fallback(monkeypatch):
    busy = gemini_client.errors.APIError(429, {"error": {"message": "busy", "status": "RESOURCE_EXHAUSTED"}})
    used = _fake_client(monkeypatch, [busy, busy, busy, busy, GOOD])
    res = gemini_client.generate_json([], "p", PackScan)
    assert used == ["main"] * 4 + ["fallback"] and res.model_id == "fallback"


def test_gemini_bad_json_retried_once(monkeypatch):
    used = _fake_client(monkeypatch, ["{oops", GOOD])
    assert gemini_client.generate_json([], "p", PackScan).data.items[0].brand_name == "Panadol"
    _fake_client(monkeypatch, ["{oops", "{still bad"])
    with pytest.raises(gemini_client.GeminiError) as e:
        gemini_client.generate_json([], "p", PackScan)
    assert e.value.code == "gemini_bad_json" and e.value.http_status == 502


def test_gemini_403_is_setup(monkeypatch):
    _fake_client(monkeypatch, [gemini_client.errors.APIError(403, {"error": {"message": "free tier"}})])
    with pytest.raises(gemini_client.GeminiError) as e:
        gemini_client.generate_json([], "p", PackScan)
    assert e.value.code == "gemini_setup"
