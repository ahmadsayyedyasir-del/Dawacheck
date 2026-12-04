"""Live end-to-end check of DRAP discovery -> human review -> approval, through the real browser UI.

Needs: the backend on :8000 and the frontend on :5173 (see README), internet access to dra.gov.pk, and
Playwright (`pip install playwright && playwright install chromium`, or channel="msedge" on Windows).
It contacts the real DRAP website (about 20 polite requests) and WRITES to the backend's database: run it against
a scratch database (DATABASE_URL=sqlite:///some/temp.db) unless you want the approval kept.

    python scripts/e2e_drap_review.py [--alert 71] [--product ...] [--batch ...] [--generic ...] [--manufacturer ...]

The reviewer's corrections (--product, --batch, --generic, --manufacturer) must be what *you* read on the DRAP PDF: the script approves them
as a person would. Defaults are alert 71 as published on 4 Dec 2026, whose web page shows the wrong table.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

API, WEB = "http://localhost:8000/api", "http://localhost:5173/"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--alert", default="71")
    ap.add_argument("--product", default="Kanadex-N Cream 15 g")
    ap.add_argument("--batch", default="L8-33")
    ap.add_argument("--generic", default="Dexamethasone + Neomycin")
    ap.add_argument("--manufacturer", default="ISIS Pharmaceuticals & Chemical Works, Karachi")
    ap.add_argument("--shots", type=Path, default=Path("e2e_shots"))
    ap.add_argument("--channel", default="msedge")
    args = ap.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    ok = True

    def step(name, cond, extra=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"  {'OK  ' if cond else 'FAIL'} {name} {extra}".rstrip())

    for url in (API + "/health", WEB):
        for _ in range(60):
            try:
                urllib.request.urlopen(url, timeout=2)
                break
            except Exception:
                time.sleep(0.5)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel, headless=True)
        page = browser.new_page(viewport={"width": 1100, "height": 900})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(WEB)
        page.get_by_role("button", name="DRAP alerts").click()
        before = page.get_by_text("alerts saved").first.inner_text()
        print(f"1) Saved alerts before: {before}")

        print("2) Check DRAP now (real dra.gov.pk)")
        t0 = time.monotonic()
        page.get_by_role("button", name="Check DRAP now").click()
        page.wait_for_function("() => /Just checked|Can't reach|No DRAP source|Try again/.test(document.body.innerText)",
                               timeout=420000)
        took = time.monotonic() - t0
        summary = page.locator("p[aria-live=polite]").inner_text() if page.locator("p[aria-live=polite]").count() else ""
        step("discovery ran", "Just checked" in summary, f"({took:.0f} s) {summary}")
        page.screenshot(path=str(args.shots / "1_discovered.png"), full_page=True)

        print(f"3) Review alert {args.alert}")
        card = page.get_by_role("article", name=f"DRAP notice {args.alert}")
        expect(card).to_be_visible(timeout=10000)
        text = card.inner_text()
        step("waiting for review", "Waiting for review" in text)
        step("doubts listed", "Check these before approving" in text, "")
        step("source link", card.get_by_role("link", name="Open the DRAP page").get_attribute("href").startswith(
            "https://www.dra.gov.pk/"))
        pdf = card.locator("p", has_text="PDF check:")
        pdf_line = pdf.inner_text() if pdf.count() else "(no PDF check shown)"
        print("     " + pdf_line)
        before_alerts = json.load(urllib.request.urlopen(API + "/alerts"))["count"]
        step("not trusted before approval", args.alert not in {
            a["alert_no"] for a in json.load(urllib.request.urlopen(API + "/alerts"))["alerts"]})
        card.screenshot(path=str(args.shots / "2_card_before.png"))

        approve = card.get_by_role("button", name="Approve and use for batch checks")
        step("approve disabled until confirmed", approve.is_disabled())
        card.get_by_label("Product name").first.fill(args.product)
        card.get_by_label("Batch numbers (comma-separated)").first.fill(args.batch)
        card.get_by_label("Generic name").first.fill(args.generic)
        card.get_by_label("Manufacturer").first.fill(args.manufacturer)
        card.get_by_label("Save this product's batches").first.check()
        card.get_by_label("Note (optional)").fill("Product and batch read from the DRAP PDF (web table is wrong).")
        card.get_by_label("compared every batch number", exact=False).check()
        approve.click()
        expect(card.get_by_text("Approved: used for batch checks")).to_be_visible(timeout=15000)
        step("approved in UI", True)
        if card.get_by_role("button", name="Show history").count():  # opens by itself after an action
            card.get_by_role("button", name="Show history").click()
        page.wait_for_timeout(500)
        card.screenshot(path=str(args.shots / "3_card_approved.png"))
        hist = card.inner_text()
        step("history shows approval", "approved" in hist and "alert added" in hist)

        print("4) Trusted alerts")
        alerts = json.load(urllib.request.urlopen(API + "/alerts"))
        mine = [a for a in alerts["alerts"] if a["alert_no"] == args.alert]
        step("alert saved once", alerts["count"] == before_alerts + 1 and len(mine) == 1)
        if mine:
            a = mine[0]
            step("record", a["source"] == "drap_review" and a["batch_nos"] == [args.batch]
                 and a["source_url"].startswith("https://www.dra.gov.pk/") and a["verified_on"] is not None,
                 json.dumps({k: a[k] for k in ("product_name", "batch_nos", "source", "verified_on", "source_url")}))
        expect(page.get_by_text(args.product).first).to_be_visible(timeout=10000)
        step("listed under saved alerts", page.get_by_text("found on DRAP, approved here").count() >= 1)
        page.screenshot(path=str(args.shots / "4_saved_alerts.png"), full_page=True)

        print("5) Tabs")
        page.get_by_role("tab", name="Approved").click()
        expect(page.get_by_role("article", name=f"DRAP notice {args.alert}")).to_be_visible(timeout=10000)
        page.get_by_role("tab", name="Safety information").click()
        page.wait_for_timeout(800)
        step("safety information listed", page.get_by_text("not used to check packs", exact=False).count() >= 1)
        step("no console errors", not errors, str(errors[:3]))
        browser.close()

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
