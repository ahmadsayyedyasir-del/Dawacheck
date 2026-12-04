"""DRAP discovery -> extraction -> human review -> trusted alerts -> batch matching.

Every test runs offline on pages and PDFs saved from dra.gov.pk on 4 Dec 2026 (tests/fixtures/drap/), served by a
fake "site" through the real PoliteFetcher. Nothing here touches the network.
"""
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text

from app import db as dbmod
from app.config import get_settings
from app.main import app, init_db
from app.models import Alert, DrapDiscovery
from app.routers import drap as drap_router
from app.services import drap_discovery as disc
from app.services import drap_extract as X
from app.services import drap_feed

FIX = Path(__file__).parent / "fixtures" / "drap"
UP = "https://www.dra.gov.pk/wp-content/uploads/2026/12/"
ROUTES = {
    disc.ROBOTS_URL: "robots.txt",
    drap_feed.FEED_URL: "feed.xml",
    disc.RECALL_PAGE: "recall_cat.html",
    disc.RECALL_PAGE + "page/2/": "recall_cat_p2.html",
    disc.ALL_UPDATES: "all_updates.html",
    disc.SAFETY_PAGE: "safety_cat.html",
    UP + "71.-Recall-Alert-Kanadex-N-cream-ISIS.pdf": "alert71.pdf",
    UP + "70.-Rapid-Alert-Ortivin-nasal-spray-Euthyrox-tab.pdf": "alert70.pdf",
    UP + "68.-Recall-Alert-Biowin-SJG-Vet.pdf": "alert68.pdf",
    UP + "67.-Recall-Alert-Preva-28F-tablets-Aries.pdf": "alert67.pdf",
}
RECALL = "https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/"
URL_71 = RECALL + ("71-recall-alert-adulterated-substandard-misbranded-kanadex-n-cream-manufactured-by-isis-"
                   "pharmaceuticals-chemical-works-karachi/")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def fixture(name: str) -> bytes:
    return (FIX / name).read_bytes()


class FakeSite:
    """Serves the saved DRAP files at their real URLs; anything else is a 404. `pages` overrides a file's bytes."""

    def __init__(self, pages: dict[str, bytes] | None = None, down: bool = False, robots: bytes | None = None):
        self.pages, self.down, self.robots, self.calls = pages or {}, down, robots, []

    def __call__(self, url: str) -> disc.Response:
        self.calls.append(url)
        if self.down:
            raise disc.FetchError("Can't reach dra.gov.pk (ConnectError).")
        if url == disc.ROBOTS_URL and self.robots is not None:
            return disc.Response(200, "text/plain", self.robots, url)
        name = ROUTES.get(url)
        if name is None:
            return disc.Response(404, "text/html", b"not found", url)
        body = self.pages.get(name) or fixture(name)
        return disc.Response(200, "application/pdf" if name.endswith(".pdf") else "text/html", body, url)


_PDF_MEMO: dict[bytes, X.PdfCheck] = {}
_real_parse_pdf = X.parse_pdf


def _memo_parse_pdf(data: bytes) -> X.PdfCheck:
    """Same result as parse_pdf (pure), parsed once per PDF to keep the suite fast."""
    if data not in _PDF_MEMO:
        _PDF_MEMO[data] = _real_parse_pdf(data)
    r = _PDF_MEMO[data]
    return X.PdfCheck(r.status, list(r.batch_nos), list(r.unreadable), r.drap_ref, r.detail)


@pytest.fixture(autouse=True)
def fast_pdfs(monkeypatch):
    monkeypatch.setattr(X, "parse_pdf", _memo_parse_pdf)


@pytest.fixture
def client(tmp_path, monkeypatch):
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(get_settings(), "DRAP_MIN_INTERVAL_S", 0)
    with TestClient(app) as c:
        yield c
    dbmod.engine.dispose()


def use_site(monkeypatch, site: FakeSite, max_requests: int = 40) -> FakeSite:
    monkeypatch.setattr(drap_router, "make_fetcher",
                        lambda: disc.PoliteFetcher(get=site, delay_s=0, max_requests=max_requests))
    return site


def discover(client, **params):
    r = client.post("/api/drap/discover", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def by_no(client) -> dict[str, dict]:
    return {d["alert_no"]: d for d in client.get("/api/drap/discoveries").json()["discoveries"] if d["alert_no"]}


def scan_pack(client, monkeypatch, batch_no, brand="Kanadex-N Cream", confidence=0.9):
    from app.routers import checks as checks_router
    from app.schemas import PackItem, PackScan
    from app.services.extract import PackExtraction
    item = PackItem(brand_name=brand, batch_no=batch_no, exp_raw="12/2028", has_2d_barcode=False,
                    legibility="clear", confidence=confidence, image_index=0)
    monkeypatch.setattr(checks_router, "extract_packs",
                        lambda imgs: PackExtraction(PackScan(items=[item], image_issue="none"), False, "m", 1))
    cid = client.post("/api/checks").json()["check_id"]
    [p] = client.post(f"/api/checks/{cid}/packs", files=[("images", ("a.png", PNG, "image/png"))]).json()["packs"]
    return p


# ---------------------------------------------------------------- HTML extraction (real pages)

def recall_pages():
    return {p.alert_no: p for p in X.parse_category(fixture("recall_cat.html"), disc.RECALL_PAGE)[0]}


def test_html_extraction_of_real_recall_page():
    pages = recall_pages()
    assert sorted(pages, key=int) == [str(n) for n in range(62, 72)]
    p70 = pages["70"]
    assert p70.kind == "rapid_alert" and p70.drap_ref == "I/S/12-26-70" and p70.action_date == date(2026, 12, 4)
    assert [(x.product_name, x.batch_nos) for x in p70.products] == [
        ("Otrivin Nasal Spray", ["JB3A"]), ("Euthyrox 100ug tablets", ["G02RBQ"])]
    assert p70.products[0].generic_name == "Xylometazoline Hydrochloride"
    assert p70.products[0].classification == "unregistered" and not any(x.issues for x in p70.products)
    assert p70.pdf_url.endswith("70.-Rapid-Alert-Ortivin-nasal-spray-Euthyrox-tab.pdf")  # not the reporting form


def test_two_batches_in_one_cell_are_split():
    ferris = recall_pages()["67"].products[1]
    assert ferris.product_name == "Ferris 100mg Injection" and ferris.batch_nos == ["26G041", "25M032"]


def test_swapped_columns_are_detected_and_read_correctly():
    myteka, betawis, promass = recall_pages()["69"].products
    assert myteka.batch_nos == ["155964"] and not any("swapped" in i for i in myteka.issues)
    assert betawis.batch_nos == ["26E050"] and betawis.manufacturer.startswith("Caraway")
    assert any("swapped" in i for i in betawis.issues)
    assert promass.batch_nos == ["042"] and any("very short" in i for i in promass.issues)


def test_corrupted_batch_is_never_saved():
    [biowin] = recall_pages()["68"].products
    assert biowin.batch_nos == [] and len(biowin.unreadable_batches) == 1
    assert any("cannot be read" in i for i in biowin.issues)


def test_wrong_table_on_page_is_flagged():
    """Alert 71's web page shows the Betawis-G row of alert 69; its title and PDF are about Kanadex-N."""
    [row] = recall_pages()["71"].products
    assert row.product_name.startswith("Betawis-G")
    assert any("not named in the notice title" in i for i in row.issues)


def test_missing_batch_number_is_flagged():
    html = fixture("recall_cat.html").decode("utf-8").replace("<td>809E</td>", "<td></td>")
    p66 = {p.alert_no: p for p in X.parse_category(html, disc.RECALL_PAGE)[0]}["66"]
    assert p66.products[0].batch_nos == [] and any("no batch number" in i for i in p66.products[0].issues)


def test_page_without_product_table():
    page = X.parse_alert_page(b"<html><article><h1 class='entry-title'>99. Recall Alert: X</h1>"
                              b"<div class='entry-content'><p>text</p></div></article></html>", URL_71)
    assert page.products == [] and "No product table" in page.issues[0]
    assert X.parse_alert_page(b"<html><body>maintenance</body></html>", URL_71).issues


@pytest.mark.parametrize("cell, batches, unreadable, note", [
    ("8186 8181", ["8186", "8181"], [], None),
    ("26G041\n25M032", ["26G041", "25M032"], [], None),
    ("AS-208", ["AS-208"], [], None),
    ("Batch No: 155964", ["155964"], [], None),
    ("V2605�", [], ["V2605�"], "cannot be read"),
    ("V2605É", [], ["V2605É"], "cannot be read"),
    ("042", ["042"], [], "very short"),
    ("FER 504265", ["504265"], [], "does not look like"),
    ("", [], [], None),
])
def test_split_batches(cell, batches, unreadable, note):
    out = X.split_batches(cell)
    assert out.batch_nos == batches and out.unreadable == unreadable
    assert (note is None and not out.issues) or (note and any(note in i for i in out.issues))


def test_dates_and_classification():
    assert X.parse_date("4th December, 2026") == date(2026, 12, 4)
    assert X.parse_date("December 2, 2026") == date(2026, 12, 2)
    assert X.parse_date("2026-12-04T11:34:42+05:00") == date(2026, 12, 4)
    assert X.parse_date("31st February, 2026") is None and X.parse_date(None) is None
    assert X.classification_of("Rapid Alert: Unregistered Advil") == "unregistered"
    assert X.classification_of("declared as Spurious") == "falsified"
    assert X.classification_of("Adulterated Lebterex") == "substandard"


def test_all_updates_and_safety_pages():
    items = X.parse_all_updates(fixture("all_updates.html"), disc.ALL_UPDATES)
    kinds = {i.kind for i in items}
    assert {"recall", "rapid_alert", "other"} <= kinds and items[0].alert_no == "71"
    safety, _ = X.parse_category(fixture("safety_cat.html"), disc.SAFETY_PAGE)
    assert safety and all(s.kind == "safety" and not s.products for s in safety)


def test_real_feed_with_feedparser():
    items = drap_feed.parse_feed(fixture("feed.xml"))
    assert len(items) == 10 and items[0].alert_no == "71" and items[0].published_on == date(2026, 12, 4)


# ---------------------------------------------------------------- PDF extraction (real PDFs)

def test_pdf_batch_column():
    assert X.parse_pdf(fixture("alert70.pdf")).batch_nos == ["JB3A", "G02RBQ"]
    assert X.parse_pdf(fixture("alert67.pdf")).batch_nos == ["8177", "8182", "8183", "8184", "8179", "8178",
                                                             "26G041", "25M032"]
    p71 = X.parse_pdf(fixture("alert71.pdf"))
    assert p71.status == "read" and p71.batch_nos == ["L8-33"] and p71.drap_ref == "I/S/12-26-71"
    p68 = X.parse_pdf(fixture("alert68.pdf"))
    assert p68.batch_nos == [] and len(p68.unreadable) == 1   # broken in DRAP's PDF too


def test_pdf_cross_check():
    pages = recall_pages()
    assert X.cross_check_pdf(pages["70"], X.parse_pdf(fixture("alert70.pdf"))) == []
    assert X.cross_check_pdf(pages["67"], X.parse_pdf(fixture("alert67.pdf"))) == []
    issues = X.cross_check_pdf(pages["71"], X.parse_pdf(fixture("alert71.pdf")))
    assert any("L833" in i and "PDF lists" in i for i in issues) and any("26E050" in i for i in issues)


def test_broken_pdf_does_not_crash():
    assert X.parse_pdf(b"%PDF-1.4 broken").status == "error"
    assert X.parse_pdf(b"not a pdf").status == "error"


# ---------------------------------------------------------------- polite fetching

def test_fetcher_obeys_robots_hosts_and_budget():
    site = FakeSite(robots=b"User-agent: *\nDisallow: /category/safety_info/product_recalls/recall_alerts/\n")
    f = disc.PoliteFetcher(get=site, delay_s=0, max_requests=3)
    with pytest.raises(disc.FetchError, match="robots.txt"):
        f.fetch(disc.RECALL_PAGE)
    with pytest.raises(disc.FetchError, match="Only https://dra.gov.pk"):
        f.fetch("https://example.org/feed/")
    assert f.fetch(drap_feed.FEED_URL)            # robots.txt + feed = 2 requests
    assert f.fetch(disc.ALL_UPDATES)              # 3
    with pytest.raises(disc.FetchError, match="Request limit"):
        f.fetch(disc.SAFETY_PAGE)
    assert site.calls == [disc.ROBOTS_URL, drap_feed.FEED_URL, disc.ALL_UPDATES]


def test_fetcher_pauses_between_requests():
    slept = []
    f = disc.PoliteFetcher(get=FakeSite(), delay_s=1.5, sleep=slept.append)
    f.fetch(drap_feed.FEED_URL)
    f.fetch(disc.ALL_UPDATES)
    assert len(slept) == 2 and all(0 < s <= 1.5 for s in slept)  # before the feed and before All Updates


def test_robots_unavailable_means_nothing_is_fetched():
    def get(url):
        return disc.Response(503 if url == disc.ROBOTS_URL else 200, "text/html", b"x", url)
    with pytest.raises(disc.FetchError, match="robots.txt"):
        disc.PoliteFetcher(get=get, delay_s=0).fetch(drap_feed.FEED_URL)


# ---------------------------------------------------------------- discovery run + SQLite

def test_first_run_discovers_and_never_writes_alerts(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    seed_alerts = client.get("/api/alerts").json()["count"]
    body = discover(client)
    s = body["run"]["summary"]
    assert body["run"]["status"] == "partial"   # older single pages are 404 in the fixture site
    assert s["new"] >= 20 and s["skipped_not_alerts"] > 0 and s["pdfs_read"] >= 4
    assert client.get("/api/alerts").json()["count"] == seed_alerts   # discovery never writes trusted alerts

    d = by_no(client)
    # 71: page table and PDF disagree -> pending, needs review, nothing guessed
    assert d["71"]["review_status"] == "pending" and d["71"]["extraction_status"] == "needs_review"
    assert any("L833" in i for i in d["71"]["issues"]) and d["71"]["pdf_check"]["batch_nos"] == ["L8-33"]
    assert d["71"]["source_url"] == URL_71 and d["71"]["published_on"] == "2026-12-04"
    # 70 and 67: every batch is already in the seed and the PDF agrees -> already saved, nothing to approve
    assert d["70"]["review_status"] == "already_saved" and d["70"]["extraction_status"] == "complete"
    assert d["67"]["review_status"] == "already_saved"
    assert all(p["saved"] and p["saved"]["same_batches"] for p in d["67"]["products"])
    # 68: corrupted batch in page and PDF -> pending, no batch to include
    assert d["68"]["review_status"] == "pending"
    assert d["68"]["products"][0]["batch_nos"] == [] and d["68"]["products"][0]["include"] is False
    # safety communications are listed but have nothing to approve
    safety = [x for x in client.get("/api/drap/discoveries", params={"kind": "safety"}).json()["discoveries"]]
    assert safety and all(x["review_status"] == "not_applicable" for x in safety)
    # older alerts listed only on All Updates wait for a later run instead of hammering DRAP
    assert s["not_read_yet"] > 0


def test_second_run_finds_no_duplicates(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    first = client.get("/api/drap/discoveries").json()["discoveries"]
    body = discover(client)
    again = client.get("/api/drap/discoveries").json()["discoveries"]
    assert len(again) == len(first) and body["run"]["summary"]["new"] == 0
    assert body["run"]["summary"]["unchanged"] >= 10
    with dbmod.SessionLocal() as db:
        urls = list(db.scalars(select(DrapDiscovery.source_url)))
        assert len(urls) == len(set(urls))
    hist = client.get("/api/drap/discoveries/%d" % by_no(client)["71"]["id"]).json()["events"]
    assert [e["event"] for e in hist].count("discovered") == 1


def test_changed_notice_goes_back_to_review_but_trusted_alert_stays(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    assert by_no(client)["70"]["review_status"] == "already_saved"
    html = fixture("recall_cat.html").decode("utf-8").replace("<td>JB3A</td>", "<td>JB3B</td>")
    use_site(monkeypatch, FakeSite(pages={"recall_cat.html": html.encode("utf-8")}))
    body = discover(client)
    assert body["run"]["summary"]["changed"] == 1
    d70 = by_no(client)["70"]
    assert d70["review_status"] == "pending" and d70["changed_after_review"] is True
    assert "JB3B" in d70["products"][0]["batch_nos"]
    assert scan_pack(client, monkeypatch, "JB3A", brand="Otrivin")["alert_status"] == "ALERT_MATCH"  # still trusted
    assert scan_pack(client, monkeypatch, "JB3B", brand="Otrivin")["alert_status"] != "ALERT_MATCH"  # not approved


def test_more_recall_pages_reach_older_alerts(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client, pages=2)
    d = by_no(client)
    assert d["59"]["review_status"] == "already_saved" and d["53"]["review_status"] == "already_saved"
    assert d["60"]["products"][0]["batch_nos"] == ["P100808587", "P100933951", "P100830101"]
    assert any("no batch number" in i for i in d["61"]["products"][0]["issues"])


def test_discovery_is_rate_limited_and_survives_outages(client, monkeypatch):
    use_site(monkeypatch, FakeSite(down=True))
    r = client.post("/api/drap/discover")
    assert r.status_code == 502 and r.json()["error"] == "drap_unreachable"
    monkeypatch.setattr(get_settings(), "DRAP_MIN_INTERVAL_S", 3600)
    use_site(monkeypatch, FakeSite())
    r = client.post("/api/drap/discover")
    assert r.status_code == 429 and r.json()["error"] == "too_soon"


def test_partial_outage_keeps_what_worked(client, monkeypatch):
    site = FakeSite()
    original = site.__call__

    class HalfSite(FakeSite):
        def __call__(self, url):
            if url == disc.ALL_UPDATES:
                raise disc.FetchError("dra.gov.pk did not answer within 20 s.")
            return original(url)
    use_site(monkeypatch, HalfSite())
    body = discover(client)
    assert body["run"]["status"] == "partial"
    assert any(e["source"] == "all_updates" for e in body["run"]["errors"])
    assert "71" in by_no(client)


# ---------------------------------------------------------------- human review -> trusted alerts -> matching

KANADEX = {"product_name": "Kanadex-N Cream 15 g", "generic_name": "Dexamethasone + Neomycin",
           "manufacturer": "ISIS Pharmaceuticals & Chemical Works, Karachi", "classification": "substandard",
           "reason": "Declared adulterated, substandard and misbranded by DTL Punjab, Faisalabad.",
           "batch_nos": ["L8-33"], "include": True}


def test_pending_batches_are_not_used_for_matching(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    p = scan_pack(client, monkeypatch, "L8-33")
    assert p["alert_status"] == "NO_ALERT_FOUND" and "does not mean the medicine is safe" in p["alert_note"]


def test_approve_edited_alert_then_batch_matching(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    d71 = by_no(client)["71"]
    # The reviewer replaces the wrong web-page row (Betawis-G 26E050) with the PDF's product.
    r = client.post(f"/api/drap/discoveries/{d71['id']}/approve",
                    json={"products": [KANADEX], "source_checked": True, "note": "Read from the DRAP PDF."})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["review_status"] == "approved" and out["reviewed_at"] and len(out["approved_alert_ids"]) == 1
    assert [e["event"] for e in out["events"]][-2:] == ["alert_added", "approved"]

    [alert] = [a for a in client.get("/api/alerts").json()["alerts"] if a["alert_no"] == "71"]
    assert alert["source"] == "drap_review" and alert["discovery_id"] == d71["id"]
    assert alert["verified_on"] == date.today().isoformat() and alert["source_url"] == URL_71
    assert alert["alert_date"] == "2026-12-04" and alert["batch_nos"] == ["L8-33"]

    exact = scan_pack(client, monkeypatch, "Batch No. L8-33")
    assert exact["alert_status"] == "ALERT_MATCH" and exact["alert"]["source_url"] == URL_71
    assert exact["alert"]["source"] == "drap_review" and exact["alert"]["verified_on"] == date.today().isoformat()
    assert "exactly" in exact["alert_note"] and "also matches" in exact["alert_note"]
    assert scan_pack(client, monkeypatch, "18-33")["alert_status"] == "POSSIBLE_MATCH"   # L <-> 1 look-alike
    assert scan_pack(client, monkeypatch, None)["alert_status"] == "UNREADABLE"
    assert scan_pack(client, monkeypatch, "L8-33", confidence=0.4)["alert_status"] == "UNREADABLE"
    assert scan_pack(client, monkeypatch, "Q9-99")["alert_status"] == "NO_ALERT_FOUND"

    again = client.post(f"/api/drap/discoveries/{d71['id']}/approve",
                        json={"products": [KANADEX], "source_checked": True})
    assert again.status_code == 409


@pytest.mark.parametrize("change, message", [
    ({"source_checked": False}, "Confirm that you compared"),
    ({"products": [{**KANADEX, "batch_nos": []}]}, "at least one batch"),
    ({"products": [{**KANADEX, "batch_nos": ["V2605�"]}]}, "cannot be read"),
    ({"products": [{**KANADEX, "batch_nos": ["L8-33", "l833"]}]}, "listed twice"),
    ({"products": [{**KANADEX, "include": False}]}, "Include at least one product"),
    ({"products": [{**KANADEX, "product_name": ""}]}, "product_name is required"),
])
def test_approval_is_validated(client, monkeypatch, change, message):
    use_site(monkeypatch, FakeSite())
    discover(client)
    d71 = by_no(client)["71"]
    r = client.post(f"/api/drap/discoveries/{d71['id']}/approve",
                    json={"products": [KANADEX], "source_checked": True, **change})
    assert r.status_code == 422 and message in r.json()["detail"], r.json()
    assert by_no(client)["71"]["review_status"] == "pending"
    assert "71" not in {a["alert_no"] for a in client.get("/api/alerts").json()["alerts"]}


def test_reject_defer_and_draft(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    d = by_no(client)
    i68, i71 = d["68"]["id"], d["71"]["id"]
    assert client.post(f"/api/drap/discoveries/{i68}/reject", json={"reason": ""}).status_code == 422
    r = client.post(f"/api/drap/discoveries/{i68}/reject", json={"reason": "Veterinary product, batch unreadable."})
    assert r.json()["review_status"] == "rejected" and r.json()["review_note"].startswith("Veterinary")
    r = client.post(f"/api/drap/discoveries/{i68}/defer", json={"note": "Ask DRAP for the batch."})
    assert r.json()["review_status"] == "deferred"   # a rejection can be undone

    draft = {**KANADEX, "batch_nos": ["L8-33"]}
    r = client.put(f"/api/drap/discoveries/{i71}/draft", json={"products": [draft], "note": "PDF differs"})
    body = r.json()
    assert r.status_code == 200 and body["has_draft"] and body["review_status"] == "pending"
    assert body["products"][0]["product_name"] == "Kanadex-N Cream 15 g"
    assert body["extracted_products"][0]["product_name"].startswith("Betawis-G")   # extraction kept as read
    assert "71" not in {a["alert_no"] for a in client.get("/api/alerts").json()["alerts"]}   # a draft is not trusted

    client.post(f"/api/drap/discoveries/{i71}/approve", json={"products": [KANADEX], "source_checked": True})
    assert client.post(f"/api/drap/discoveries/{i71}/reject", json={"reason": "oops"}).status_code == 409
    assert client.get("/api/drap/discoveries/99999").status_code == 404
    assert client.get("/api/drap/discoveries", params={"status": "approved"}).json()["counts"]["approved"] == 1


def test_approved_correction_of_a_seed_alert_survives_restart(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    d69 = by_no(client)["69"]
    products = [{k: p[k] for k in ("product_name", "generic_name", "manufacturer", "classification", "reason",
                                   "batch_nos", "include")} for p in d69["products"]]
    products[2]["reason"] = "Reviewed: substandard (bacterial endotoxins), DTL Multan."
    r = client.post(f"/api/drap/discoveries/{d69['id']}/approve", json={"products": products, "source_checked": True})
    assert r.status_code == 200, r.text
    alerts = [a for a in client.get("/api/alerts").json()["alerts"] if a["alert_no"] == "69"]
    assert len(alerts) == 3   # updated the 3 seed records, no duplicates ("Myteka 10mg..." vs "Myteka Film ...")
    init_db()   # restart: the seed sync must not revert what the reviewer approved
    promass = [a for a in client.get("/api/alerts").json()["alerts"] if a["batch_nos"] == ["042"]][0]
    assert promass["source"] == "drap_review" and promass["reason"].startswith("Reviewed:")


def test_history_records_every_step(client, monkeypatch):
    use_site(monkeypatch, FakeSite())
    discover(client)
    d71 = by_no(client)["71"]
    client.post(f"/api/drap/discoveries/{d71['id']}/approve", json={"products": [KANADEX], "source_checked": True})
    client.post("/api/alerts/import", json={"alerts": [{
        "alert_no": "99", "product_name": "Testmed", "classification": "recall", "reason": "test",
        "source_url": RECALL + "99/", "batch_nos": ["TM1"]}]})
    events = [e["event"] for e in client.get("/api/drap/history").json()]
    for e in ("seed_added", "discovered", "extracted", "matches_saved_alert", "alert_added", "approved",
              "import_added"):
        assert e in events, e
    runs = client.get("/api/drap/runs").json()
    assert runs[0]["summary"]["new"] > 0 and runs[0]["requests_made"] > 5


def test_discoveries_persist_in_sqlite(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'persist.db').as_posix()}"
    monkeypatch.setattr(get_settings(), "DRAP_MIN_INTERVAL_S", 0)
    use_site(monkeypatch, FakeSite())
    dbmod.init_engine(url)
    with TestClient(app) as c:
        discover(c)
        d71 = by_no(c)["71"]
        c.post(f"/api/drap/discoveries/{d71['id']}/approve", json={"products": [KANADEX], "source_checked": True})
    dbmod.engine.dispose()
    dbmod.init_engine(url)   # a new process on the same file
    try:
        with TestClient(app) as c:
            assert by_no(c)["71"]["review_status"] == "approved"
            assert scan_pack(c, monkeypatch, "L8-33")["alert_status"] == "ALERT_MATCH"
    finally:
        dbmod.engine.dispose()


def test_old_database_gets_discovery_tables(tmp_path):
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    eng = create_engine(url)
    with eng.begin() as c:   # the alerts table as it was before this change (no discovery_id)
        c.execute(text("CREATE TABLE alerts (id INTEGER PRIMARY KEY, alert_no VARCHAR, alert_date DATE, "
                       "product_name VARCHAR, generic_name VARCHAR, manufacturer VARCHAR, classification VARCHAR, "
                       "reason TEXT, source_url VARCHAR, verified_on DATE, source VARCHAR, created_at DATETIME, "
                       "updated_at DATETIME)"))
        c.execute(text("INSERT INTO alerts (alert_no, product_name, classification, reason, source_url, source) "
                       "VALUES ('90', 'Manual Med', 'recall', 'typed by a person', 'https://www.dra.gov.pk/', "
                       "'manual')"))
    eng.dispose()
    dbmod.init_engine(url)
    try:
        init_db()
        insp = inspect(dbmod.engine)
        assert "discovery_id" in {c["name"] for c in insp.get_columns("alerts")}
        assert {"drap_discoveries", "drap_events", "drap_runs"} <= set(insp.get_table_names())
        with dbmod.SessionLocal() as db:
            assert db.scalars(select(Alert).where(Alert.alert_no == "90")).one().reason == "typed by a person"
    finally:
        dbmod.engine.dispose()


def test_seconds_until_allowed():
    class R:
        started_at = disc.utcnow()

    class DB:
        def scalars(self, q):
            class S:
                def first(self_inner):
                    return R()
            return S()
    assert 0 < disc.seconds_until_allowed(DB(), 60) <= 60
    assert disc.seconds_until_allowed(DB(), 0) == 0
