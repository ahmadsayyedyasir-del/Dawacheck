// Safety rules on the result slips: the NO_ALERT_FOUND sentence, the English + Urdu disclaimer, the DRAP link,
// and no "safe" anywhere else.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import ResultCard, { DRAP_ALERTS_URL, RxLineCard } from "./ResultCard.jsx";
import { DISCLAIMER_EN, DISCLAIMER_UR } from "./Disclaimer.jsx";

afterEach(cleanup);

const PACK = {
  id: 10,
  image_index: 0,
  confidence: 0.93,
  brand_name: "Panadol",
  generic_name: "Paracetamol",
  strength: "500mg",
  dosage_form: "tablet",
  manufacturer: "Demo Pharma",
  reg_no: "012345",
  batch_no: "PX1234",
  exp_raw: "EXP 03/2028",
  exp_date: "2028-03-31",
  alert_status: "NO_ALERT_FOUND",
  alert: null,
  alert_note: "Batch PX1234 is not in any of the 12 DRAP alerts saved in this app. This does not mean the medicine is safe.",
  expiry_status: "OK",
  expiry_note: "Expires 2028-03-31, more than 90 days from today.",
  legibility: "clear",
  has_2d_barcode: false,
};

const ALERT = {
  alert_no: "71",
  alert_date: "2026-12-04",
  product_name: "Kanadex-N Cream",
  reason: "Declared substandard",
  source_url: "https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/71-recall-alert/",
  verified_on: "2026-12-04",
  source: "drap_review",
};

// Every visible text node that contains the word "safe" (not "safety").
const safeWords = (root) => (root.textContent.match(/\bsafe\b[^.]*\.?/gi) || []).map((t) => t.trim());

describe("result slip", () => {
  it("NO_ALERT_FOUND always says it does not mean the medicine is safe, exactly once", () => {
    render(<ResultCard pack={PACK} />);
    const card = screen.getByRole("article");
    expect(within(card).getAllByText(/This does not mean the medicine is safe\./)).toHaveLength(1);
    expect(within(card).getByText("Why:")).toBeTruthy();
    expect(within(card).getByText(/not in any of the 12 DRAP alerts/)).toBeTruthy();
  });

  it("shows the sentence even when the backend sent no note", () => {
    render(<ResultCard pack={{ ...PACK, alert_note: null }} />);
    expect(screen.getByText(/This does not mean the medicine is safe\./)).toBeTruthy();
  });

  it("prints the disclaimer in English and Urdu and links to DRAP", () => {
    render(<ResultCard pack={PACK} />);
    const card = screen.getByRole("article");
    expect(within(card).getByText(DISCLAIMER_EN)).toBeTruthy();
    expect(within(card).getByText(DISCLAIMER_UR).getAttribute("dir")).toBe("rtl");
    expect(within(card).getByRole("link", { name: "DRAP recall alerts" }).getAttribute("href")).toBe(DRAP_ALERTS_URL);
  });

  it("an alert match has a red bar, the alert number, its DRAP page and no word 'safe'", () => {
    const pack = { ...PACK, alert_status: "ALERT_MATCH", alert: ALERT, alert_note: "Batch PX1234 is listed in alert 71." };
    render(<ResultCard pack={pack} />);
    const card = screen.getByRole("article");
    expect(card.className).toContain("border-l-red");
    expect(within(card).getByText("71").className).toContain("font-mono");
    expect(within(card).getByRole("link", { name: "Open the DRAP page" }).getAttribute("href")).toBe(ALERT.source_url);
    expect(within(card).getByText(/Do not use it until a pharmacist has checked it/)).toBeTruthy();
    expect(safeWords(card)).toEqual([]);
  });

  it("a prescription line slip carries the disclaimer once, not again on its nested pack", () => {
    const line = { id: 1, line_no: 1, drug_text: "Panadol", strength: "500mg", frequency_raw: "BD", duration_raw: "5 days" };
    const result = { line_id: 1, pack_id: 10, status: "MATCHES_READING", reason: "Name and strength match.", schedule_ur: "دن میں دو بار", schedule_en: "Twice a day" };
    render(<RxLineCard line={line} result={result} pack={PACK} />);
    expect(screen.getAllByText(DISCLAIMER_EN)).toHaveLength(1);
    expect(screen.getAllByText(DISCLAIMER_UR)).toHaveLength(1);
    expect(screen.getByText("Name and strength match.")).toBeTruthy();
    expect(safeWords(document.body)).toEqual(["safe."]);
  });
});
