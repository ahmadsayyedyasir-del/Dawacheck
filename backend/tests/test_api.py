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

    def fake(images, budget=None):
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


def test_bad_photo_blocks_only_packs_without_a_batch(client, monkeypatch):
    # decision 8 is per pack: image_issue alone never stops the DRAP check of a batch that was read
    _mock_extract(monkeypatch, PackScan(items=[_item(batch_no="380531"), _item(batch_no=None, image_index=0)],
                                        image_issue="glare", retake_advice="Tilt the pack."))
    check_id = client.post("/api/checks").json()["check_id"]
    body = client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))]).json()
    read, blank = body["packs"]
    assert read["alert_status"] == "ALERT_MATCH"  # 380531 is in a seeded DRAP alert: the check ran
    assert blank["alert_status"] == "UNREADABLE" and "No batch number could be read" in blank["alert_note"]
    assert body["image_issue"] == "glare" and body["retake_advice"] == "Tilt the pack."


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
    import json
    from app.config import SEED_ALERTS
    seeded = json.loads(SEED_ALERTS.read_text(encoding="utf-8"))["alerts"]
    assert len(alerts) == len(seeded)
    nos = [a["alert_no"] for a in alerts]
    assert "59" in nos and "53" in nos
    assert alerts[nos.index("59")]["batch_nos"] == ["380531"]
    new = dict(alert_no="60", product_name="Test 5mg", classification="recall", reason="r",
               source_url="https://www.dra.gov.pk/category/safety_info/product_recalls", batch_nos=["AB-12"])
    r = client.post("/api/alerts", json=new)
    assert r.status_code == 200 and r.json()["batch_nos"] == ["AB-12"]
    assert r.json()["source"] == "manual" and r.json()["verified_on"]  # entered from the DRAP page today
    r = client.post("/api/alerts", json={**new, "classification": "fake"})
    assert r.status_code == 422 and r.json()["error"] == "validation"
    r = client.post("/api/alerts", json={**new, "alert_no": "61", "source_url": "https://example.org"})
    assert r.status_code == 422 and "dra.gov.pk" in r.json()["detail"]  # only verifiable DRAP sources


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


def _busy(code=429):
    status = "RESOURCE_EXHAUSTED" if code == 429 else "UNAVAILABLE"
    return gemini_client.errors.APIError(code, {"error": {"message": "busy", "status": status}})


def test_gemini_429_then_fallback(monkeypatch):
    used = _fake_client(monkeypatch, [_busy(), _busy(), GOOD])
    res = gemini_client.generate_json([], "p", PackScan)
    assert used == ["main", "main", "fallback"] and res.model_id == "fallback"


def test_both_models_429_is_quota_exhausted(monkeypatch):
    used = _fake_client(monkeypatch, [_busy()] * 10)
    with pytest.raises(gemini_client.GeminiError) as e:
        gemini_client.generate_json([], "p", PackScan)
    assert (e.value.http_status, e.value.code) == (429, "quota_exhausted")
    assert used == ["main", "main", "fallback"]  # never more than 3 calls


def test_503_is_still_busy(monkeypatch):
    used = _fake_client(monkeypatch, [_busy(429), _busy(503), _busy(429)])  # main's last answer was 503
    with pytest.raises(gemini_client.GeminiError) as e:
        gemini_client.generate_json([], "p", PackScan)
    assert e.value.code == "gemini_busy" and len(used) == 3


def test_bad_json_retry_stays_within_3_calls(monkeypatch):
    used = _fake_client(monkeypatch, [_busy(), _busy(), "{oops", GOOD])
    with pytest.raises(gemini_client.GeminiError) as e:
        gemini_client.generate_json([], "p", PackScan)
    assert e.value.code == "gemini_bad_json" and len(used) == 3


def test_quota_exhausted_http_429_without_cache(client, cache_dir, monkeypatch):
    used = _fake_client(monkeypatch, [_busy()] * 10)
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", False)
    check_id = client.post("/api/checks").json()["check_id"]
    r = client.post(f"/api/checks/{check_id}/packs", files={"images": ("a.jpg", JPG_A, "image/jpeg")})
    assert r.status_code == 429 and r.json()["error"] == "quota_exhausted" and len(used) == 3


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


# ---- demo cache fallback (no network: Gemini is faked) ----

JPG_A = b"\xff\xd8\xff" + b"A" * 64  # not decodable: shrink_image passes it through unchanged
JPG_B = b"\xff\xd8\xff" + b"B" * 64


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    return tmp_path / "cache"


def _seed(images, scan, model="saved-model"):
    from app.services import demo_cache
    demo_cache.write(demo_cache.cache_key("packs", images), "packs", model, scan.model_dump())


def test_cache_used_when_gemini_fails(cache_dir, monkeypatch):
    from app.services import extract
    busy = gemini_client.errors.APIError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    _fake_client(monkeypatch, [busy] * 5)
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", False)
    _seed([JPG_A], PackScan(items=[_item()], image_issue="none"))
    r = extract.extract_packs([(JPG_A, "image/jpeg")])
    assert r.cached and r.model_id == "saved-model" and r.scan.items[0].brand_name == "Panadol"


def test_no_cache_keeps_gemini_error(cache_dir, monkeypatch):
    from app.services import extract
    busy = gemini_client.errors.APIError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    _fake_client(monkeypatch, [busy] * 5)
    with pytest.raises(gemini_client.GeminiError) as e:
        extract.extract_packs([(JPG_A, "image/jpeg")])
    assert e.value.code == "quota_exhausted"


def test_demo_cache_combines_per_image_answers(cache_dir, monkeypatch):
    from app.services import extract
    used = _fake_client(monkeypatch, [])
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", True)
    _seed([JPG_A], PackScan(items=[_item(brand_name="A")], image_issue="none"))
    _seed([JPG_B], PackScan(items=[_item(brand_name="B")], image_issue="none"))
    r = extract.extract_packs([(JPG_B, "image/jpeg"), (JPG_A, "image/jpeg")])
    assert used == [] and r.cached
    assert [(it.brand_name, it.image_index) for it in r.scan.items] == [("B", 0), ("A", 1)]


def test_multi_image_success_saves_per_image(cache_dir, monkeypatch):
    from app.services import extract
    two = PackScan(items=[_item(brand_name="A", image_index=0), _item(brand_name="B", image_index=1)],
                   image_issue="none").model_dump_json()
    _fake_client(monkeypatch, [two])
    extract.extract_packs([(JPG_A, "image/jpeg"), (JPG_B, "image/jpeg")])
    _fake_client(monkeypatch, [])
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", True)
    r = extract.extract_packs([(JPG_B, "image/jpeg")])
    assert r.cached and r.scan.items[0].brand_name == "B" and r.scan.items[0].image_index == 0


# ---- P4: prescription, confirm, compare (extractors mocked) ----

def _mock_rx(monkeypatch, scan, cached=False):
    from app.schemas import RxScan  # noqa: F401
    from app.services.extract import RxExtraction
    monkeypatch.setattr(checks_router, "extract_prescription",
                        lambda data, mime: RxExtraction(scan, cached, "mock-model", 10))


def _rx(*lines, issue="none"):
    from app.schemas import RxLine, RxScan
    return RxScan(lines=[RxLine(**ln) for ln in lines], image_issue=issue)


AUG = dict(line_no=1, drug_text="Augmentn", strength="625mg", frequency_raw="1+0+1", duration_raw="5 days",
           legibility="partial", confidence=0.62)
BRU = dict(line_no=2, drug_text="Brufen", strength="400mg", frequency_raw="SOS", legibility="clear", confidence=0.9)


def test_full_prescription_flow(client, monkeypatch):
    check_id = client.post("/api/checks").json()["check_id"]
    assert client.post(f"/api/checks/{check_id}/compare").json()["error"] == "validation"  # 422 before confirm

    _mock_rx(monkeypatch, _rx(AUG, BRU), cached=True)
    r = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["cached"] is True
    lines = r.json()["lines"]
    assert [ln["confirmed"] for ln in lines] == [False, False]
    assert client.post(f"/api/checks/{check_id}/compare").status_code == 422  # draft is not confirmed

    # PUT must list every line exactly once
    one = [{"id": lines[0]["id"], "drug_text": "Augmentin"}]
    assert client.put(f"/api/checks/{check_id}/prescription", json={"lines": one}).status_code == 422
    edits = [
        {"id": lines[0]["id"], "drug_text": "Augmentin", "strength": "625mg", "frequency_raw": "1+0+1",
         "duration_raw": "5 days"},
        {"id": lines[1]["id"], "drug_text": "Brufen", "strength": "400mg", "frequency_raw": "SOS", "duration_raw": ""},
    ]
    r = client.put(f"/api/checks/{check_id}/prescription", json={"lines": edits})
    assert r.status_code == 200
    assert [(ln["confirmed"], ln["edited"]) for ln in r.json()["lines"]] == [(True, True), (True, False)]

    _mock_extract(monkeypatch, PackScan(items=[
        _item(brand_name="Augmentin", generic_name="amoxicillin", strength="625 mg", batch_no="X1", image_index=0),
        _item(brand_name="Panadol", generic_name="paracetamol", strength="500mg", batch_no="B.No. 380531", image_index=1),
    ], image_issue="none"))
    packs = client.post(f"/api/checks/{check_id}/packs",
                        files=[("images", ("a.png", PNG, "image/png")), ("images", ("b.png", PNG, "image/png"))]).json()
    r = client.post(f"/api/checks/{check_id}/compare")
    assert r.status_code == 200
    body = r.json()
    assert [(x["status"], x["pack_id"]) for x in body["results"]] == [
        ("MATCHES_READING", packs["packs"][0]["id"]), ("NOT_FOUND_IN_PACKS", None)]
    assert body["results"][0]["schedule_ur"] == "صبح ایک، رات ایک، ۵ دن تک"
    assert body["results"][0]["schedule_en"] == "Morning: 1, Night: 1, for 5 days"
    [extra] = body["extra_packs"]
    assert extra["pack_id"] == packs["packs"][1]["id"] and extra["status"] == "NOT_ON_PRESCRIPTION"
    assert "did not match any line" in extra["reason"]
    assert body["overall"] == "RED"  # the extra pack's batch is in DRAP alert 59
    assert body["english_summary"].startswith("Problem found.")

    got = client.get(f"/api/checks/{check_id}").json()
    assert got["status"] == "compared" and got["overall"] == "RED" and got["compare"] == body
    assert got["urdu_summary"] == body["urdu_summary"]
    # re-posting the prescription after compare is not allowed
    r = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")})
    assert r.status_code == 422


def test_prescription_retake_saves_no_draft(client, monkeypatch):
    check_id = client.post("/api/checks").json()["check_id"]
    _mock_rx(monkeypatch, _rx(AUG, issue="blur"))
    r = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["image_issue"] == "blur" and r.json()["lines"] == []
    assert client.get(f"/api/checks/{check_id}").json()["status"] == "new"


def test_prescription_needs_exactly_one_photo(client, monkeypatch):
    _mock_rx(monkeypatch, _rx(AUG))
    check_id = client.post("/api/checks").json()["check_id"]
    files = [("image", ("a.png", PNG, "image/png")), ("image", ("b.png", PNG, "image/png"))]
    r = client.post(f"/api/checks/{check_id}/prescription", files=files)
    assert r.status_code == 400 and r.json()["error"] == "bad_file"
    assert client.put("/api/checks/999/prescription", json={"lines": []}).status_code == 404


def test_compare_with_zero_packs(client, monkeypatch):
    _mock_rx(monkeypatch, _rx(BRU))
    check_id = client.post("/api/checks").json()["check_id"]
    ln = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")}).json()["lines"][0]
    client.put(f"/api/checks/{check_id}/prescription", json={"lines": [{"id": ln["id"], "drug_text": "Brufen",
                                                                       "strength": "400mg", "frequency_raw": "SOS"}]})
    body = client.post(f"/api/checks/{check_id}/compare").json()
    assert body["results"][0]["status"] == "NOT_FOUND_IN_PACKS" and body["overall"] == "AMBER"


def test_prescription_cache_fallback(cache_dir, monkeypatch):
    from app.services import demo_cache, extract
    _fake_client(monkeypatch, [_busy()] * 5)
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", False)
    with pytest.raises(gemini_client.GeminiError) as e:
        extract.extract_prescription(JPG_A, "image/jpeg")
    assert e.value.code == "quota_exhausted"
    demo_cache.write(demo_cache.cache_key("prescription", [JPG_A]), "prescription", "saved", _rx(AUG).model_dump())
    _fake_client(monkeypatch, [_busy()] * 5)
    r = extract.extract_prescription(JPG_A, "image/jpeg")
    assert r.cached and r.scan.lines[0].drug_text == "Augmentn"


def test_flow_with_instructions_and_explanations(client, monkeypatch):
    """Notes are editable and reach the Urdu schedule; every pack and line carries Python's explanation."""
    check_id = client.post("/api/checks").json()["check_id"]
    _mock_rx(monkeypatch, _rx({**AUG, "drug_text": "Augmentin", "notes": "after meals"}))
    lines = client.post(f"/api/checks/{check_id}/prescription",
                        files={"image": ("rx.png", PNG, "image/png")}).json()["lines"]
    assert lines[0]["notes"] == "after meals"
    put = [{"id": lines[0]["id"], "drug_text": "Augmentin", "strength": "625mg", "frequency_raw": "1+0+1",
            "duration_raw": "5 days", "notes": "after meals, empty stomach"}]
    r = client.put(f"/api/checks/{check_id}/prescription", json={"lines": put})
    assert r.status_code == 200 and r.json()["lines"][0]["edited"] is True  # notes changed

    scan = PackScan(items=[_item(brand_name="Augmentin", generic_name="amoxicillin", strength="625 mg",
                                 batch_no="B.No. 380531", exp_raw="EXP 01/2025", mfg_raw="01/2023")],
                    image_issue="none")
    _mock_extract(monkeypatch, scan)
    [p] = client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))]).json()["packs"]
    assert p["alert_status"] == "ALERT_MATCH" and "exactly" in p["alert_note"]
    assert p["alert"]["product_name"].startswith("Sandostatin") and p["alert"]["source_url"].startswith("https://www.dra.gov.pk/")
    assert p["expiry_status"] == "EXPIRED" and "ago" in p["expiry_note"]

    body = client.post(f"/api/checks/{check_id}/compare").json()
    [res] = body["results"]
    assert res["status"] == "MATCHES_READING" and "625mg = 625 mg" in res["reason"]
    assert "کھانے کے بعد، خالی پیٹ" in res["schedule_ur"] and "After meals, On an empty stomach" in res["schedule_en"]
    assert "زائد المیعاد" in res["schedule_ur"] and "DRAP alert 59" in res["schedule_en"]
    assert body["overall"] == "RED"
    stored = client.get(f"/api/checks/{check_id}").json()
    assert stored["packs"][0]["expiry_note"] == p["expiry_note"]  # explanations are saved with the check


def test_bad_photo_note(client, monkeypatch):
    # no batch read + a photo issue: the note gives the photo problem as the reason
    _mock_extract(monkeypatch, PackScan(items=[_item(batch_no=None)], image_issue="glare", retake_advice="Tilt the pack."))
    check_id = client.post("/api/checks").json()["check_id"]
    [p] = client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))]).json()["packs"]
    assert p["alert_status"] == "UNREADABLE" and "glare" in p["alert_note"]


def test_empty_name_allowed_only_on_unreadable_line(client, monkeypatch):
    check_id = client.post("/api/checks").json()["check_id"]
    unread = dict(line_no=3, drug_text="", legibility="unreadable", confidence=0.1)
    _mock_rx(monkeypatch, _rx(AUG, unread))
    lines = client.post(f"/api/checks/{check_id}/prescription",
                        files={"image": ("rx.png", PNG, "image/png")}).json()["lines"]
    aug, bad = lines
    # an empty name on a readable (partial) line is refused
    body = {"lines": [{"id": aug["id"], "drug_text": ""}, {"id": bad["id"], "drug_text": ""}]}
    r = client.put(f"/api/checks/{check_id}/prescription", json=body)
    assert r.status_code == 422 and "Line 1" in r.json()["detail"]
    # left empty on the unreadable line: accepted, stays empty, and is never compared
    body = {"lines": [{"id": aug["id"], "drug_text": "Augmentn", "strength": "625mg", "frequency_raw": "1+0+1",
                       "duration_raw": "5 days"}, {"id": bad["id"], "drug_text": "  "}]}
    r = client.put(f"/api/checks/{check_id}/prescription", json=body)
    assert r.status_code == 200 and r.json()["lines"][1]["drug_text"] == ""
    r = client.post(f"/api/checks/{check_id}/compare").json()
    # the partial line was confirmed unedited, so it is not trusted either
    assert [x["status"] for x in r["results"]] == ["CHECK_WITH_PHARMACIST", "CHECK_WITH_PHARMACIST"]
    assert "Medicine 2 (name not readable)" in r["english_summary"]


def test_low_confidence_clear_line_needs_a_pharmacist(client, monkeypatch):
    check_id = client.post("/api/checks").json()["check_id"]
    shaky = dict(line_no=1, drug_text="Brufen", strength="400mg", frequency_raw="SOS", legibility="clear", confidence=0.85)
    _mock_rx(monkeypatch, _rx(shaky))
    [ln] = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")}).json()["lines"]
    body = {"lines": [{k: ln[k] for k in ("id", "drug_text", "strength", "frequency_raw", "duration_raw", "notes")}]}
    assert client.put(f"/api/checks/{check_id}/prescription", json=body).status_code == 200  # confirmed unedited
    _mock_extract(monkeypatch, PackScan(items=[_item(brand_name="Brufen", generic_name="ibuprofen", strength="400mg",
                                                     batch_no="Z9")], image_issue="none"))
    client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))])
    [res] = client.post(f"/api/checks/{check_id}/compare").json()["results"]
    assert res["status"] == "CHECK_WITH_PHARMACIST" and res["pack_id"] is not None
