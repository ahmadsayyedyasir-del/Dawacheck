// Chat assistant: open/close, chips, error state, Urdu RTL, photo attach-then-send, history sent with each
// question, no "does not mean safe" line in chat bubbles, Demo mode offline (no backend call).
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api.js", () => ({ chatAsk: vi.fn(), chatPhoto: vi.fn() }));

import * as api from "../api.js";
import ChatAssistant, { recentHistory } from "./ChatAssistant.jsx";
import { EMERGENCY_EN, HEALTH_EN, HEALTH_UR, demoRoute } from "./chatDemo.js";
import { LangProvider } from "../i18n/lang.jsx";
import data from "../demo/samples.json";

const NOT_SAFE_EN = "This does not mean the medicine is safe.";
const NOT_SAFE_UR = "اس کا مطلب یہ نہیں کہ دوا ٹھیک ہے۔";
const REPLY = "Pack 1 (Panadol 500mg): GREY.";

function renderChat(props = {}, lang = "en") {
  return render(
    <LangProvider initial={lang}>
      <ChatAssistant checkId={7} colour="AMBER" {...props} />
    </LangProvider>,
  );
}

const log = () => screen.getByTestId("chat-log");
const openChat = (name = "Ask about this result") => userEvent.click(screen.getByRole("button", { name }));
const jpeg = () => new File([new Uint8Array([0xff, 0xd8, 0xff])], "pack.jpg", { type: "image/jpeg" });
const noSafeLine = () => {
  expect(log().textContent).not.toContain(NOT_SAFE_EN);
  expect(log().textContent).not.toContain(NOT_SAFE_UR);
  expect(log().textContent).not.toMatch(/\bsafe\b/i);
};

beforeEach(() => {
  window.sessionStorage.clear();
  api.chatAsk.mockReset();
  api.chatPhoto.mockReset();
  URL.createObjectURL = vi.fn(() => "blob:pack-photo");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  cleanup();
  document.documentElement.dir = "ltr";
  document.documentElement.lang = "en";
});

describe("ChatAssistant", () => {
  it("opens from the floating button and closes again", async () => {
    renderChat();
    expect(screen.queryByRole("dialog")).toBeNull();
    await openChat();
    expect(screen.getByRole("dialog", { name: "Ask DawaCheck" })).toBeTruthy();
    expect(screen.getByText("Answers only from your check. Not medical advice.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Close chat" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("sends a chip about the check on screen; the reply has no disclaimer line", async () => {
    api.chatAsk.mockResolvedValue({ reply: REPLY, check_id: 7, source: "gemini", route: "check" });
    renderChat();
    await openChat();
    await userEvent.click(screen.getByRole("button", { name: "Why is this AMBER?" }));
    expect(api.chatAsk).toHaveBeenCalledWith(
      expect.objectContaining({ checkId: 7, message: "Why is this AMBER?", lang: "en", history: [] }),
    );
    expect(await within(log()).findByText(REPLY)).toBeTruthy();
    noSafeLine();
  });

  it("sends the last 8 messages (300 characters each) with the next question", async () => {
    const old = Array.from({ length: 10 }, (_, i) => ({ role: i % 2 ? "bot" : "user", text: `m${i} ${"x".repeat(400)}` }));
    window.sessionStorage.setItem("dawacheck.chat.history", JSON.stringify([...old, { role: "note", text: "note" }]));
    api.chatAsk.mockResolvedValue({ reply: REPLY, check_id: 7, source: "gemini", route: "check" });
    renderChat();
    await openChat();
    await userEvent.type(screen.getByLabelText("Type your question"), "iski expiry?{Enter}");
    const { history } = api.chatAsk.mock.calls[0][0];
    expect(history).toHaveLength(8);
    expect(history[0].text.startsWith("m2 ")).toBe(true);
    expect(history.every((h) => h.text.length <= 300 && (h.role === "user" || h.role === "bot"))).toBe(true);
  });

  it("recentHistory marks photo messages and never includes the photo itself", () => {
    const h = recentHistory([{ role: "user", text: "iski expiry?", photo: "blob:x" }, { role: "bot", text: "ok" }]);
    expect(h).toEqual([{ role: "user", text: "[pack photo] iski expiry?" }, { role: "bot", text: "ok" }]);
  });

  it("choosing a photo attaches it with a preview and does not send it", async () => {
    renderChat();
    await openChat();
    await userEvent.upload(screen.getByTestId("chat-photo-input"), jpeg());
    const preview = screen.getByTestId("chat-attachment");
    expect(within(preview).getByRole("img", { name: "Pack photo" }).getAttribute("src")).toBe("blob:pack-photo");
    expect(api.chatPhoto).not.toHaveBeenCalled();
    expect(api.chatAsk).not.toHaveBeenCalled();
    await userEvent.click(within(preview).getByRole("button", { name: "Remove photo" }));
    expect(screen.queryByTestId("chat-attachment")).toBeNull();
    expect(api.chatPhoto).not.toHaveBeenCalled();
  });

  it("sends photo + text as one message, shows both in the bubble, a spinner while sending, then the new check", async () => {
    let finish;
    api.chatPhoto.mockReturnValue(new Promise((r) => (finish = r)));
    api.chatAsk.mockResolvedValue({ reply: REPLY, check_id: 42, source: "gemini", route: "check" });
    renderChat();
    await openChat();
    const file = jpeg();
    await userEvent.upload(screen.getByTestId("chat-photo-input"), file);
    await userEvent.type(screen.getByLabelText("Type your question"), "iski expiry kya hai?");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(api.chatPhoto).toHaveBeenCalledTimes(1);
    expect(api.chatPhoto).toHaveBeenCalledWith(expect.objectContaining({ checkId: 7, file, message: "iski expiry kya hai?" }));
    const bubble = log().querySelector('[data-role="user"]');
    expect(within(bubble).getByRole("img", { name: "Pack photo" })).toBeTruthy();
    expect(within(bubble).getByText("iski expiry kya hai?")).toBeTruthy();
    expect(within(screen.getByTestId("chat-attachment")).getByRole("status", { name: "Reading the photo" })).toBeTruthy();

    finish({ reply: `The expiry is 2028-09-30.\n\n${REPLY}`, check_id: 42, source: "gemini", route: "photo" });
    expect(await within(log()).findByText("The expiry is 2028-09-30.")).toBeTruthy();
    expect(screen.queryByTestId("chat-attachment")).toBeNull();
    expect(within(log()).getByText("Now talking about the pack in your photo.")).toBeTruthy();
    noSafeLine();
    // Only that there was a photo is stored, never the photo.
    const saved = JSON.parse(window.sessionStorage.getItem("dawacheck.chat.history"));
    expect(saved[0]).toEqual({ role: "user", text: "iski expiry kya hai?", hasPhoto: true });

    await userEvent.click(screen.getByRole("button", { name: "What is the expiry?" }));
    expect(api.chatAsk).toHaveBeenCalledWith(expect.objectContaining({ checkId: 42 }));
  });

  it("a photo alone can be sent", async () => {
    api.chatPhoto.mockResolvedValue({ reply: REPLY, check_id: 43, source: "python", route: "photo" });
    renderChat({ checkId: null, colour: null });
    await openChat();
    await userEvent.upload(screen.getByTestId("chat-photo-input"), jpeg());
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(api.chatPhoto).toHaveBeenCalledWith(expect.objectContaining({ checkId: null, message: "" }));
    expect(await within(log()).findByText(REPLY)).toBeTruthy();
  });

  it("refuses a photo that is too big, without sending", async () => {
    renderChat();
    await openChat();
    const big = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "big.jpg", { type: "image/jpeg" });
    await userEvent.upload(screen.getByTestId("chat-photo-input"), big);
    expect((await screen.findByRole("alert")).textContent).toContain("larger than 5 MB");
    expect(screen.queryByTestId("chat-attachment")).toBeNull();
  });

  it("shows an error with retry, and the chat keeps working", async () => {
    api.chatAsk
      .mockResolvedValueOnce({ error: "network", detail: "offline" })
      .mockResolvedValueOnce({ reply: REPLY, check_id: 7, source: "python", route: "check" });
    renderChat();
    await openChat();
    await userEvent.type(screen.getByLabelText("Type your question"), "What is the expiry?{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Can't reach the backend");
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await within(log()).findByText(REPLY)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("clear chat empties the history", async () => {
    window.sessionStorage.setItem("dawacheck.chat.history", JSON.stringify([{ role: "user", text: "old question" }]));
    renderChat();
    await openChat();
    expect(within(log()).getByText("old question")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Clear chat" }));
    expect(within(log()).queryByText("old question")).toBeNull();
    expect(window.sessionStorage.getItem("dawacheck.chat.history")).toBeNull();
  });

  it("shows Urdu labels and chips, page right-to-left, and sends lang=ur", async () => {
    api.chatAsk.mockResolvedValue({ reply: "ڈبہ 1: سرمئی۔", check_id: 7, source: "python", route: "check" });
    renderChat({}, "ur");
    expect(document.documentElement.dir).toBe("rtl");
    await openChat("اس نتیجے کے بارے میں پوچھیں");
    expect(screen.getByRole("dialog", { name: "ڈوا چیک سے پوچھیں" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "میعاد کب ختم ہوتی ہے؟" }));
    expect(api.chatAsk).toHaveBeenCalledWith(expect.objectContaining({ lang: "ur" }));
    const line = await within(log()).findByText("ڈبہ 1: سرمئی۔");
    expect(line.getAttribute("dir")).toBe("auto");
  });

  it("works offline in Demo mode: sample answers, app, greeting, medicine info and emergency", async () => {
    const red = data.samples.find((s) => s.key === "red").check;
    renderChat({ demo: true, demoCheck: red, checkId: null, colour: "RED" });
    await openChat();
    expect(screen.getByText("Demo mode: answers come from the sample, offline.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Why is this RED?" }));
    expect(within(log()).getByText(/^Overall: RED\./)).toBeTruthy();
    expect(within(log()).getByText(/is listed in DRAP alert/)).toBeTruthy();
    const ask = (q) => userEvent.type(screen.getByLabelText("Type your question"), `${q}{Enter}`);
    await ask("Waht is DawaCheck?");
    expect(within(log()).getByText(/^DawaCheck reads the photos/)).toBeTruthy();
    await ask("assalam o alaikum");
    expect(within(log()).getByText(/^Hello! I can explain this check/)).toBeTruthy();
    await ask("paracetamol kya hai?");
    expect(within(log()).getAllByText(HEALTH_EN)).toHaveLength(1);
    expect(within(log()).getByText(HEALTH_UR)).toBeTruthy();
    await ask("seene mein dard ho raha hai");
    expect(within(log()).getByText(EMERGENCY_EN)).toBeTruthy();
    expect(api.chatAsk).not.toHaveBeenCalled();
    expect(api.chatPhoto).not.toHaveBeenCalled();
    noSafeLine();
  });

  it("Demo mode routes like the backend", () => {
    expect(demoRoute("What is Panadol used for?")).toBe("drug_info");
    expect(demoRoute("Panadol ke sath brufen le sakta hun?")).toBe("drug_info");
    expect(demoRoute("kya ye meri sehat ke liye theek hai?")).toBe("health");
    expect(demoRoute("What is the expiry?")).toBe("check");
    expect(demoRoute("Does it match the prescription?")).toBe("check");
    expect(demoRoute("what can you do?")).toBe("app");
    expect(demoRoute("I took too many pills")).toBe("emergency");
  });

  it("Demo mode sends questions about the assistant to the app answer, but check words stay on the check", () => {
    for (const q of ["what can you not do?", "What are your limits?", "who are you?", "How can I use this app?", "help",
      "aap kya nahi kar sakte?", "kaise use karun?", "آپ کیا نہیں کر سکتے؟"]) {
      expect(demoRoute(q)).toBe("app");
    }
    for (const q of ["Why this result?", "What is the expiry?", "help me with the expiry", "iski expiry?"]) {
      expect(demoRoute(q)).toBe("check");
    }
  });
});
