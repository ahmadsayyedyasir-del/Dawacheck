// Regression: 1 prescription + 4 packs must show every pack on the result page: paired packs on their line,
// the rest as "Not on the prescription" rows, including a pack whose name could not be read.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import CompareTable from "./CompareTable.jsx";
import { resultItems } from "./slip.js";

afterEach(cleanup);

const pack = (id, image_index, brand_name, batch_no, exp_raw, extra = {}) => ({
  id, image_index, brand_name, generic_name: null, strength: null, batch_no, exp_raw, has_2d_barcode: false,
  legibility: brand_name ? "clear" : "unreadable", confidence: brand_name ? 0.95 : 0, alert_status: batch_no ? "NO_ALERT_FOUND" : "UNREADABLE",
  alert: null, alert_note: null, expiry_status: exp_raw ? "OK" : "UNKNOWN", exp_date: null, expiry_note: null, ...extra,
});
const line = (id, line_no, drug_text) => ({
  id, line_no, drug_text, strength: null, frequency_raw: null, duration_raw: null, notes: null,
  legibility: "clear", confidence: 0.95, confirmed: true, edited: false,
});

const check = {
  check_id: 1, status: "compared", overall: "AMBER",
  lines: [line(11, 1, "Cipro"), line(12, 2, "Omeprazole")],
  packs: [pack(1, 0, "cran max", "65120", "09/28"), pack(2, 1, null, "617", "01-2029"),
    pack(3, 2, "Omega", "250972", "06/27"), pack(4, 3, null, null, null)],
  compare: {
    overall: "AMBER",
    results: [
      { line_id: 11, pack_id: null, status: "NOT_FOUND_IN_PACKS", name_score: 0.3, reason: "No pack matched." },
      { line_id: 12, pack_id: 3, status: "MATCH", name_score: 1, reason: "Same medicine." },
    ],
    extra_packs: [1, 2, 4].map((id) => ({ pack_id: id, status: "NOT_ON_PRESCRIPTION", reason: "Not on the prescription." })),
  },
};

describe("result page pack rows", () => {
  it("gives every pack a row: paired, or Not on the prescription", () => {
    const items = resultItems({ mode: "compare", check });
    const shown = items.filter((i) => i.pack).map((i) => i.pack.id).sort();
    expect(shown).toEqual([1, 2, 3, 4]);
    expect(items).toHaveLength(2 + 3);
  });

  it("draws 4 pack rows in the table, including the unreadable ones", () => {
    render(<CompareTable items={resultItems({ mode: "compare", check })} />);
    const rows = screen.getAllByRole("row").filter((r) => r.closest("tbody"));
    expect(rows).toHaveLength(5);
    const extra = rows.filter((r) => within(r).queryAllByText("Not on the prescription").length);
    expect(extra).toHaveLength(3);
    expect(rows.filter((r) => /Name not readable/.test(r.textContent))).toHaveLength(2);
    expect(rows.filter((r) => /Add a photo of this pack/.test(r.textContent))).toHaveLength(1); // only Cipro
  });

  it("packs-only results show one row per pack", () => {
    render(<CompareTable items={resultItems({ mode: "packs", packs: check.packs })} packsOnly />);
    expect(screen.getAllByRole("row").filter((r) => r.closest("tbody"))).toHaveLength(4);
  });
});
