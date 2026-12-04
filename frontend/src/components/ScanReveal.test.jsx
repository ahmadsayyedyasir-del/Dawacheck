// The scan reveal: ticks follow real progress, no slip before the result exists, Skip works in both phases,
// and the stamp says what is wrong for each status (never an approval).
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import ScanReveal from "./ScanReveal.jsx";
import PharmacySlip from "./PharmacySlip.jsx";
import { pickSlip, stampFor } from "./slip.js";
import { SAMPLES, sampleResult } from "../pages/Demo.jsx";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const result = (key) => sampleResult(SAMPLES.find((s) => s.key === key));
const stateOf = (name) => screen.getByText(name).closest("li").dataset.state;

describe("scan reveal", () => {
  it("ticks only the steps whose request has returned, and prints no slip before the result", () => {
    render(<ScanReveal done={["rx"]} outcome={null} />);
    expect(stateOf("Reading prescription")).toBe("done");
    expect(stateOf("Reading batch & expiry")).toBe("working");
    expect(stateOf("Matching DRAP alerts")).toBe("waiting");
    expect(stateOf("Making Urdu schedule")).toBe("waiting");
    expect(screen.queryByRole("article", { name: "DawaCheck slip" })).toBeNull();
  });

  it("even with every step ticked, nothing is printed until the outcome arrives", () => {
    render(<ScanReveal done={["rx", "batch", "drap", "urdu"]} outcome={null} />);
    expect(screen.queryByRole("article", { name: "DawaCheck slip" })).toBeNull();
    expect(screen.queryByRole("img", { name: /ALERT|CHECK|READABLE|PHARMACIST|EXPIRED|STRENGTH/ })).toBeNull();
  });

  it("marks steps that do not apply (no prescription) as not needed, not done", () => {
    render(<ScanReveal done={[]} skipped={["rx", "urdu"]} outcome={null} />);
    expect(stateOf("Reading prescription")).toBe("skipped");
    expect(stateOf("Making Urdu schedule")).toBe("skipped");
    expect(stateOf("Reading batch & expiry")).toBe("working");
  });

  it("Skip while waiting stops the animation and opens the result as soon as it exists", async () => {
    const onFinished = vi.fn();
    const { rerender } = render(<ScanReveal done={["rx"]} outcome={null} onFinished={onFinished} />);
    await userEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(screen.getByText(/Still checking/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Skip" })).toBeNull();
    expect(onFinished).not.toHaveBeenCalled();

    rerender(<ScanReveal done={["rx", "batch", "drap", "urdu"]} outcome={result("red")} onFinished={onFinished} />);
    expect(onFinished).toHaveBeenCalledTimes(1);
  });

  it("with the result in, the slip prints and the button jumps straight to it", async () => {
    const onFinished = vi.fn();
    render(<ScanReveal done={["rx", "batch", "drap", "urdu"]} outcome={result("red")} onFinished={onFinished} />);
    expect(screen.getByRole("article", { name: "DawaCheck slip" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "See full result" }));
    expect(onFinished).toHaveBeenCalledTimes(1);
  });

  it("opens the result by itself within about 6 seconds", () => {
    vi.useFakeTimers();
    const onFinished = vi.fn();
    render(<ScanReveal done={["rx", "batch", "drap", "urdu"]} outcome={result("amber")} onFinished={onFinished} />);
    act(() => vi.advanceTimersByTime(3000));
    expect(onFinished).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(3000));
    expect(onFinished).toHaveBeenCalledTimes(1);
  });
});

describe("stamp", () => {
  it.each([
    [["ALERT_MATCH", "OK"], "DRAP_ALERT"],
    [["MATCHES_READING", "NO_ALERT_FOUND", "EXPIRED"], "EXPIRED"],
    [["STRENGTH_DIFFERS", "NO_ALERT_FOUND", "OK"], "STRENGTH"],
    [["MATCHES_READING", "UNREADABLE", "OK"], "NOT_READABLE"],
    [["MATCHES_READING", "NO_ALERT_FOUND", "UNKNOWN"], "CHECK"], // unknown expiry is amber, never grey
    [["NOT_FOUND_IN_PACKS"], "CHECK"],
    [["MATCHES_READING", "NO_ALERT_FOUND", "OK"], "ASK"],
  ])("%j gets the %s stamp", (statuses, stamp) => {
    expect(stampFor(statuses)).toBe(stamp);
  });

  it.each([
    ["red", "DRAP ALERT", "border-red"],
    ["amber", "NOT READABLE", "border-amber-ink"],
    ["grey", "ASK PHARMACIST", "border-grey"],
  ])("the %s sample's slip is stamped %s", (key, text, ink) => {
    render(<PharmacySlip slip={pickSlip(result(key))} />);
    const stamp = screen.getByRole("img", { name: text });
    expect(stamp.className).toContain(ink);
    expect(within(stamp).getByText(text)).toBeTruthy();
  });

  it("no stamp text is ever a positive or approved mark", async () => {
    const { STRINGS } = await import("../i18n/strings.js");
    const stamps = Object.entries(STRINGS.en).filter(([k]) => k.startsWith("stamp."));
    expect(stamps).toHaveLength(6);
    stamps.forEach(([, text]) => expect(text).not.toMatch(/safe|ok|pass|approved|verified|genuine|clear/i));
  });

  it("a slip without a DRAP alert still says it does not mean the medicine is safe", () => {
    render(<PharmacySlip slip={pickSlip(result("grey"))} />);
    expect(screen.getByText("This does not mean the medicine is safe.")).toBeTruthy();
  });
});
