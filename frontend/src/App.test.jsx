// Whole-app tests: Urdu toggle (dir="rtl"), Demo mode with its 3 bundled samples (no network), and the safety
// rules on every sample result: only the allowed "safe" sentence, the bilingual disclaimer, "Ask a pharmacist".
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DISCLAIMER_EN, DISCLAIMER_UR } from "./components/Disclaimer.jsx";

vi.mock("./api.js", () => {
  const fail = vi.fn(async () => ({ error: "network", detail: "offline in tests" }));
  return {
    createCheck: fail,
    uploadPacks: fail,
    uploadPrescription: fail,
    confirmPrescription: fail,
    compareCheck: fail,
    getCheck: fail,
    getAlerts: fail,
    speakCheck: fail,
    getDiscoveries: fail,
    chatAsk: fail,
    chatPhoto: fail,
  };
});

import * as api from "./api.js";
import App from "./App.jsx";

// Reduced motion: the demo ticks and the slip appear at once, so the tests do not wait for animations.
beforeEach(() => {
  window.matchMedia = (q) => ({ matches: q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {} });
  window.scrollTo = () => {};
});
afterEach(() => {
  cleanup();
  document.documentElement.dir = "ltr";
  document.documentElement.lang = "en";
});

const SENTENCE = "This does not mean the medicine is safe.";
const safeWords = () => document.body.textContent.match(/\bsafe\b/gi) || [];
const sentences = () => document.body.textContent.split(SENTENCE).length - 1;

async function runSample(key) {
  await userEvent.click(screen.getByRole("button", { name: "Demo mode" }));
  const card = document.querySelector(`[data-sample="${key}"]`);
  await userEvent.click(within(card).getByRole("button", { name: "Run this sample" }));
  await userEvent.click(await screen.findByRole("button", { name: "See full result" }));
  await screen.findByRole("heading", { level: 1, name: "Your result" });
}

describe("Urdu toggle", () => {
  it("switches the labels to Urdu and the page to right-to-left", async () => {
    render(<App />);
    expect(document.documentElement.dir).toBe("ltr");
    await userEvent.click(screen.getByRole("button", { name: "اردو" }));
    expect(document.documentElement.dir).toBe("rtl");
    expect(document.documentElement.lang).toBe("ur");
    expect(screen.getByRole("button", { name: "دوائیں چیک کریں" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "اپنی تصویریں شامل کریں" })).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "EN" }));
    expect(document.documentElement.dir).toBe("ltr");
    expect(screen.getByRole("button", { name: "Check medicines" })).toBeTruthy();
  });

  it("keeps batch numbers left-to-right in an Urdu result", async () => {
    render(<App />);
    await runSample("grey");
    await userEvent.click(screen.getByRole("button", { name: "اردو" }));
    expect(screen.getByRole("heading", { level: 1, name: "آپ کا نتیجہ" })).toBeTruthy();
    const batches = screen.getAllByText("DM2611");
    expect(batches.length).toBeGreaterThan(0);
    batches.forEach((b) => {
      expect(b.getAttribute("dir")).toBe("ltr");
      expect(b.className).toContain("font-mono");
    });
  });
});

describe("Demo mode", () => {
  it("lists the 3 samples, labelled as sample data", async () => {
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Demo mode" }));
    const samples = document.querySelectorAll("[data-sample]");
    expect([...samples].map((s) => s.dataset.sample)).toEqual(["red", "amber", "grey"]);
    samples.forEach((s) => expect(within(s).getByText("Sample data")).toBeTruthy());
  });

  it.each([
    ["red", "Problem found. Contact a pharmacist before using this medicine.", { red: 1, amber: 0, grey: 1 }],
    ["amber", "Some things need checking. Ask your pharmacist.", { red: 0, amber: 3, grey: 0 }],
    ["grey", "No problems found in what we could read. Confirm with your pharmacist.", { red: 0, amber: 0, grey: 2 }],
  ])("renders the %s sample result with no network call", async (key, sentence, counts) => {
    render(<App />);
    await runSample(key);
    expect(screen.getByText(sentence)).toBeTruthy();
    expect(screen.getAllByText("Sample data").length).toBeGreaterThan(0);
    for (const [tone, n] of Object.entries(counts)) {
      expect(screen.getByTestId(`count-${tone}`).textContent).toMatch(new RegExp(`^${n}`));
    }
    Object.values(api).forEach((fn) => expect(fn).not.toHaveBeenCalled());
  });

  it("shows 'Add a photo of this pack' for a prescription line with no pack", async () => {
    render(<App />);
    await runSample("amber");
    const row = screen.getByText("Add a photo of this pack").closest("tr");
    expect(within(row).getByText("Omeprel 20mg")).toBeTruthy();
    expect(within(row).getByText("Not found in the packs")).toBeTruthy();
  });
});

describe("safety on every sample result", () => {
  it.each(["red", "amber", "grey"])("%s: 'safe' only in the required sentence, which is on every NO_ALERT_FOUND", async (key) => {
    render(<App />);
    await runSample(key);
    expect(safeWords().length).toBe(sentences());
    const rows = [...document.querySelectorAll("tbody tr")];
    const noAlertRows = rows.filter((r) => within(r).queryByText("No DRAP alert found"));
    noAlertRows.forEach((r) => expect(within(r).getByText(SENTENCE)).toBeTruthy());
    if (key !== "red") expect(noAlertRows.length).toBeGreaterThan(0);
  });

  it.each(["red", "amber", "grey"])("%s: disclaimer in English and Urdu, and 'Ask a pharmacist'", async (key) => {
    render(<App />);
    await runSample(key);
    const page = screen.getByRole("complementary", { name: "Disclaimer" });
    expect(within(page).getByText(DISCLAIMER_EN)).toBeTruthy();
    expect(within(page).getByText(DISCLAIMER_UR).getAttribute("dir")).toBe("rtl");
    expect(within(page).getByText("Ask a pharmacist before you take any medicine.")).toBeTruthy();
  });

  it("never shows a green or 'safe' verdict word in any status label", async () => {
    const { STRINGS } = await import("./i18n/strings.js");
    Object.entries(STRINGS.en)
      .filter(([k]) => k !== "card.notSafe")
      .forEach(([k, v]) => expect(`${k}: ${v}`).not.toMatch(/\bsafe\b/i));
  });
});
