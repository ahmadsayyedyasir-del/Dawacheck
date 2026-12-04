// The DRAP review workflow in the browser UI: check DRAP, see what was read and every doubt, edit, approve
// (only after confirming the source was checked), save edits, keep pending, reject. The API module is mocked.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api.js", () => ({
  getDiscoveries: vi.fn(),
  getDiscovery: vi.fn(),
  runDrapDiscovery: vi.fn(),
  saveDiscoveryDraft: vi.fn(),
  approveDiscovery: vi.fn(),
  rejectDiscovery: vi.fn(),
  deferDiscovery: vi.fn(),
}));

import * as api from "../api.js";
import DrapReview from "./DrapReview.jsx";

const URL71 = "https://dra.gov.pk/safety_info/product_recalls/recall_alerts/71-recall-alert/";

// Shaped like the real alert 71 of 4 Dec 2026: the web page shows the wrong product, the PDF shows L8-33.
const ALERT_71 = {
  id: 1,
  source_url: URL71,
  alert_no: "71",
  title: "71. Recall Alert: Adulterated, Substandard, Misbranded Kanadex-N Cream",
  kind: "recall",
  published_on: "2026-12-04",
  action_date: "2026-12-04",
  drap_ref: "II/S/12-26-71",
  classification: "substandard",
  pdf_url: "https://www.dra.gov.pk/wp-content/uploads/2026/12/71.pdf",
  found_via: ["all_updates", "recall_page", "rss"],
  discovered_at: "2026-12-04T14:00:00Z",
  last_seen_at: "2026-12-04T14:00:00Z",
  extraction_status: "needs_review",
  issues: ["The DRAP PDF lists batch(es) L833 that the web page does not."],
  problem: null,
  products: [
    {
      product_name: "Betawis-G Cream 15 g",
      generic_name: "Betamethasone + Gentamicin",
      manufacturer: "Caraway Pharmaceuticals",
      classification: "substandard",
      reason: "Declared adulterated",
      batch_nos: ["26E050"],
      unreadable_batches: [],
      issues: ['"Betawis-G Cream 15 g" is not named in the notice title.'],
      include: true,
      saved: null,
    },
  ],
  extracted_products: [],
  has_draft: false,
  pdf_check: { status: "read", batch_nos: ["L8-33"], unreadable: [], drap_ref: "I/S/12-26-71", detail: "" },
  review_status: "pending",
  reviewed_at: null,
  review_note: null,
  changed_after_review: false,
  approved_alert_ids: [],
  events: null,
};

const ALERT_68 = {
  ...ALERT_71,
  id: 2,
  alert_no: "68",
  title: "68. Recall Alert: Substandard Biowin 50mL injection (Veterinary)",
  issues: [],
  products: [
    {
      ...ALERT_71.products[0],
      product_name: "Biowin 50mL Injection",
      batch_nos: [],
      unreadable_batches: ["V2605�"],
      issues: [],
      include: false,
    },
  ],
};

const SAFETY = {
  ...ALERT_71,
  id: 3,
  alert_no: null,
  kind: "safety",
  title: "Safety Alert of Risk of severe itching after discontinuation of Cetirizine",
  extraction_status: "no_batches",
  review_status: "not_applicable",
  issues: [],
  products: [],
  pdf_check: null,
};

const RUN = {
  id: 7,
  started_at: "2026-12-04T14:00:00Z",
  finished_at: "2026-12-04T14:00:20Z",
  status: "partial",
  requests_made: 21,
  summary: { new: 32, changed: 0, unchanged: 0, already_saved: 9, not_read_yet: 19 },
  errors: [{ source: "alert_page", url: "x", error: "dra.gov.pk answered HTTP 404 for x." }],
};

function listing(discoveries) {
  return { discoveries, counts: { pending: 2, already_saved: 9, not_applicable: 10 }, last_run: null };
}

beforeEach(() => {
  vi.resetAllMocks();
  api.getDiscoveries.mockResolvedValue(listing([ALERT_71, ALERT_68]));
  api.getDiscovery.mockResolvedValue({ ...ALERT_71, events: [] });
});
afterEach(cleanup);

const card = async (name) => within(await screen.findByRole("article", { name }));

describe("DRAP review dashboard", () => {
  it("lists pending notices with links, statuses, PDF check and every doubt", async () => {
    render(<DrapReview />);
    const c = await card("DRAP notice 71");
    expect(c.getByText("Waiting for review")).toBeTruthy();
    expect(c.getByText("Needs a careful check")).toBeTruthy();
    expect(c.getByRole("link", { name: "Open the DRAP page" }).getAttribute("href")).toBe(URL71);
    expect(c.getByRole("link", { name: "Open the DRAP PDF" })).toBeTruthy();
    expect(c.getByText(/the PDF lists L8-33/)).toBeTruthy();
    expect(c.getByText(/PDF lists batch\(es\) L833/)).toBeTruthy();
    expect(c.getByText(/not named in the notice title/)).toBeTruthy();
    expect(c.getByDisplayValue("26E050")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "To review (2)" }).getAttribute("aria-selected")).toBe("true");
    expect(api.getDiscoveries).toHaveBeenCalledWith({ status: "pending,deferred" });
  });

  it("shows an unreadable batch and never fills it in", async () => {
    render(<DrapReview />);
    const c = await card("DRAP notice 68");
    expect(c.getByText(/Printed but unreadable on DRAP: V2605/)).toBeTruthy();
    expect(c.getByLabelText("Save this product's batches").checked).toBe(false);
    expect(c.getByLabelText("Batch numbers (comma-separated)").value).toBe("");
  });

  it("approves only after the reviewer confirms, sending the corrected product", async () => {
    const user = userEvent.setup();
    const onApproved = vi.fn();
    api.approveDiscovery.mockResolvedValue({ ...ALERT_71, review_status: "approved", events: [] });
    render(<DrapReview onApproved={onApproved} />);
    const c = await card("DRAP notice 71");
    const approve = c.getByRole("button", { name: "Approve and use for batch checks" });
    expect(approve.disabled).toBe(true);

    const name = c.getByLabelText("Product name");
    await user.clear(name);
    await user.type(name, "Kanadex-N Cream 15 g");
    const batches = c.getByLabelText("Batch numbers (comma-separated)");
    await user.clear(batches);
    await user.type(batches, "L8-33, L8-34");
    await user.click(c.getByLabelText(/compared every batch number/));
    expect(approve.disabled).toBe(false);
    await user.click(approve);

    await waitFor(() => expect(api.approveDiscovery).toHaveBeenCalledTimes(1));
    const [id, products, checked] = api.approveDiscovery.mock.calls[0];
    expect(id).toBe(1);
    expect(checked).toBe(true);
    expect(products[0]).toMatchObject({ product_name: "Kanadex-N Cream 15 g", batch_nos: ["L8-33", "L8-34"], include: true });
    expect(await c.findByText(/now used when a medicine pack is checked/)).toBeTruthy();
    expect(onApproved).toHaveBeenCalled();
    expect(c.getByText("Approved: used for batch checks")).toBeTruthy();
    expect(c.queryByRole("button", { name: "Approve and use for batch checks" })).toBeNull();
  });

  it("shows the backend's refusal and stays pending", async () => {
    const user = userEvent.setup();
    api.approveDiscovery.mockResolvedValue({ error: "validation", detail: "Product 1 (Betawis-G): batch number has a character that cannot be read" });
    render(<DrapReview />);
    const c = await card("DRAP notice 71");
    await user.click(c.getByLabelText(/compared every batch number/));
    await user.click(c.getByRole("button", { name: "Approve and use for batch checks" }));
    expect(await c.findByText(/cannot be read/, { selector: "[role=status]" })).toBeTruthy();
    expect(c.getByText("Waiting for review")).toBeTruthy();
  });

  it("saves edits without approving, keeps pending, and rejects only with a reason", async () => {
    const user = userEvent.setup();
    api.saveDiscoveryDraft.mockResolvedValue({ ...ALERT_71, has_draft: true, events: [] });
    api.deferDiscovery.mockResolvedValue({ ...ALERT_71, review_status: "deferred", events: [] });
    api.rejectDiscovery.mockResolvedValue({ ...ALERT_71, review_status: "rejected", review_note: "wrong table", events: [] });
    render(<DrapReview />);
    const c = await card("DRAP notice 71");

    await user.click(c.getByRole("button", { name: "Save edits" }));
    await waitFor(() => expect(api.saveDiscoveryDraft).toHaveBeenCalled());
    expect(api.saveDiscoveryDraft.mock.calls[0][1][0].batch_nos).toEqual(["26E050"]);
    expect(api.approveDiscovery).not.toHaveBeenCalled();

    await user.click(c.getByRole("button", { name: "Keep pending" }));
    await waitFor(() => expect(api.deferDiscovery).toHaveBeenCalledWith(1, null));
    expect(await c.findByText("Kept pending")).toBeTruthy();

    await user.click(c.getByRole("button", { name: "Reject" }));
    expect(c.getByText(/Write why it is rejected/)).toBeTruthy();
    expect(api.rejectDiscovery).not.toHaveBeenCalled();
    await user.type(c.getByLabelText("Reason to reject"), "wrong table");
    await user.click(c.getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(api.rejectDiscovery).toHaveBeenCalledWith(1, "wrong table"));
    expect(await c.findByText("Rejected: not used")).toBeTruthy();
  });

  it("Check DRAP now runs discovery and reports what happened", async () => {
    const user = userEvent.setup();
    api.runDrapDiscovery.mockResolvedValue({ run: RUN, counts: {} });
    render(<DrapReview />);
    await user.click(screen.getByLabelText(/Also read older alerts/));
    await user.click(screen.getByRole("button", { name: "Check DRAP now" }));
    await waitFor(() => expect(api.runDrapDiscovery).toHaveBeenCalledWith({ pages: 3 }));
    expect(await screen.findByText(/32 new, 0 changed, 0 unchanged, 9 already saved, 19 older not read yet/)).toBeTruthy();
    expect(screen.getByText(/21 requests to dra.gov.pk/)).toBeTruthy();
    expect(screen.getByText("1 problem(s) reaching DRAP")).toBeTruthy();
  });

  it("explains when DRAP cannot be checked", async () => {
    const user = userEvent.setup();
    api.runDrapDiscovery.mockResolvedValue({ error: "too_soon", detail: "DRAP was checked less than 60 s ago. Try again in 42 s." });
    render(<DrapReview />);
    await user.click(screen.getByRole("button", { name: "Check DRAP now" }));
    expect(await screen.findByText(/Try again in 42 s/)).toBeTruthy();
  });

  it("safety communications have nothing to approve", async () => {
    const user = userEvent.setup();
    api.getDiscoveries.mockImplementation(({ status }) =>
      Promise.resolve(listing(status === "not_applicable" ? [SAFETY] : [ALERT_71])));
    render(<DrapReview />);
    await user.click(await screen.findByRole("tab", { name: /Safety information/ }));
    const c = await card(`DRAP notice ${SAFETY.title}`);
    expect(c.getByText(/not used to\s+check packs/)).toBeTruthy();
    expect(c.queryByRole("button", { name: /Approve/ })).toBeNull();
  });
});

describe("DRAP review: no product read, friendly errors", () => {
  const EMPTY = { ...ALERT_71, id: 4, alert_no: "72", issues: [], products: [], pdf_check: null };

  it("offers Add product with empty fields when nothing was read", async () => {
    const user = userEvent.setup();
    api.getDiscoveries.mockResolvedValue(listing([EMPTY]));
    api.approveDiscovery.mockResolvedValue({ ...EMPTY, review_status: "approved", events: [] });
    render(<DrapReview />);
    const c = await card("DRAP notice 72");
    expect(c.getByText("No product was read from this page.")).toBeTruthy();
    expect(c.queryByLabelText("Product name")).toBeNull();

    await user.click(c.getByRole("button", { name: "Add product" }));
    expect(c.getByLabelText("Product name").value).toBe("");
    expect(c.getByLabelText("Batch numbers (comma-separated)").value).toBe("");
    expect(c.getByLabelText("Save this product's batches").checked).toBe(true);
    expect(c.getByRole("button", { name: "Add another product" })).toBeTruthy();

    // Approving an empty product is stopped here with plain words; the backend is not called.
    await user.click(c.getByLabelText(/compared every batch number/));
    await user.click(c.getByRole("button", { name: "Approve and use for batch checks" }));
    expect(c.getByText(/Product 1: add the product name\. Product 1: add at least one batch number\./)).toBeTruthy();
    expect(api.approveDiscovery).not.toHaveBeenCalled();

    await user.type(c.getByLabelText("Product name"), "Kanadex-N Cream");
    await user.type(c.getByLabelText("Batch numbers (comma-separated)"), "L8-33");
    await user.click(c.getByRole("button", { name: "Approve and use for batch checks" }));
    await waitFor(() => expect(api.approveDiscovery).toHaveBeenCalledTimes(1));
    expect(api.approveDiscovery.mock.calls[0][1][0]).toMatchObject({ product_name: "Kanadex-N Cream", batch_nos: ["L8-33"] });
  });

  it("Save edits with no product explains what to do instead of sending it", async () => {
    const user = userEvent.setup();
    api.getDiscoveries.mockResolvedValue(listing([EMPTY]));
    render(<DrapReview />);
    const c = await card("DRAP notice 72");
    await user.click(c.getByRole("button", { name: "Save edits" }));
    expect(c.getByText(/No product yet\. Press "Add product"/)).toBeTruthy();
    expect(api.saveDiscoveryDraft).not.toHaveBeenCalled();
  });

  it("turns raw validation errors into friendly messages", async () => {
    const user = userEvent.setup();
    api.saveDiscoveryDraft.mockResolvedValue({
      error: "validation",
      detail: "body.products.0.product_name: String should have at least 1 character; body.products: List should have at least 1 item after validation, not 0",
    });
    render(<DrapReview />);
    const c = await card("DRAP notice 71");
    await user.click(c.getByRole("button", { name: "Save edits" }));
    const status = await c.findByText(/Product 1: add the product name\./, { selector: "[role=status]" });
    expect(status.textContent).toContain("Add at least one product first.");
    expect(status.textContent).not.toMatch(/body\./);
  });
});
