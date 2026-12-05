// Unreadable prescription lines are never filled in, and a missing brand is never called "a different brand".
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { RxLineCard } from "./ResultCard.jsx";
import RxTable from "./RxTable.jsx";
import { statusKey } from "./StatusBadge.jsx";

afterEach(cleanup);

const PACK = {
  id: 10, image_index: 0, confidence: 0.9, brand_name: null, generic_name: "Levocetirizine", strength: "5mg",
  dosage_form: null, manufacturer: null, reg_no: null, batch_no: "LS1", exp_raw: "12-2027", exp_date: "2027-12-31",
  alert_status: "NO_ALERT_FOUND", alert: null, alert_note: "", expiry_status: "OK", expiry_note: "",
  legibility: "clear", has_2d_barcode: false,
};
const LINE = { id: 1, line_no: 1, drug_text: "Levocetirizine", strength: "5mg", frequency_raw: "HS", duration_raw: null };
const SUB = { line_id: 1, pack_id: 10, status: "SAME_GENERIC_DIFFERENT_BRAND", reason: "", schedule_ur: "رات", schedule_en: "Night" };

describe("brand wording", () => {
  it("says 'Brand not read' when the pack has no brand", () => {
    render(<RxLineCard line={LINE} result={SUB} pack={PACK} />);
    expect(screen.getByText("Brand not read")).toBeTruthy();
    expect(screen.queryByText("Same medicine, different brand")).toBeNull();
  });

  it("keeps 'Same medicine, different brand' when a different brand was read", () => {
    render(<RxLineCard line={LINE} result={SUB} pack={{ ...PACK, brand_name: "Xyzal" }} />);
    expect(screen.getByText("Same medicine, different brand")).toBeTruthy();
  });

  it("only rewords that one status", () => {
    expect(statusKey("MATCHES_READING", PACK)).toBe("status.MATCHES_READING");
    expect(statusKey("SAME_GENERIC_DIFFERENT_BRAND", null)).toBe("status.SAME_GENERIC_DIFFERENT_BRAND");
  });
});

describe("unreadable lines", () => {
  const unread = { ...LINE, id: 2, line_no: 2, drug_text: "", strength: null, legibility: "unreadable", confidence: 0.1 };

  it("an unreadable line's name is optional and says so; a readable one stays required", () => {
    const partial = { ...LINE, legibility: "partial", confidence: 0.5 };
    render(<RxTable lines={[partial, unread]} original={[partial, unread]} onChange={() => {}} />);
    const names = screen.getAllByRole("textbox").filter((el) => el.className.includes("font-semibold"));
    expect(names.map((el) => el.required)).toEqual([true, false]);
    expect(screen.getAllByText(/leave the name empty/)).toHaveLength(1);
  });

  it("an empty name is shown as unreadable, never filled in", () => {
    const result = { ...SUB, line_id: 2, pack_id: null, status: "CHECK_WITH_PHARMACIST" };
    render(<RxLineCard line={unread} result={result} pack={null} />);
    expect(screen.getByRole("heading", { name: "Line 2: name not readable" })).toBeTruthy();
  });
});
