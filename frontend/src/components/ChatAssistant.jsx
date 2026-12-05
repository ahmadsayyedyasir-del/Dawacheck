import { useEffect, useRef, useState } from "react";
import { chatAsk, chatPhoto } from "../api.js";
import { useLang } from "../i18n/lang.jsx";
import { demoPhotoReply, demoReply } from "./chatDemo.js";

// Floating chat assistant, on every page. Python routes and decides; Gemini only phrases. The backend stores
// nothing: the history lives in this tab's sessionStorage (photos only in memory, never stored), and the last
// 8 messages go with each question so follow-ups ("iski expiry?") stay on the same pack.
// A photo is attached first (preview, remove), then sent with the typed text as one message.
// Demo mode never calls the backend: answers are built from the sample check (chatDemo.js).
//
// checkId: the check on screen (null if none). colour: its RED/AMBER/GREY overall, if compared.
// demo: true in Demo mode; demoCheck: the sample check shown, if any.

const HISTORY_KEY = "dawacheck.chat.history";
const SESSION_KEY = "dawacheck.chat.session";
const MAX_MESSAGES = 40;
const MAX_LEN = 500;
const MAX_PHOTO = 5 * 1024 * 1024;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
const HISTORY_SENT = 8; // recent messages sent with each question (the backend also keeps only 8)
const HISTORY_CHARS = 300;

// What is saved in sessionStorage: never the photo itself, only that there was one.
const forStorage = (m) => {
  const { photo, ...rest } = m;
  return photo ? { ...rest, hasPhoto: true } : rest;
};

// The recent messages sent to the backend, before the new one.
export function recentHistory(messages) {
  return messages
    .filter((m) => m.role === "user" || m.role === "bot")
    .slice(-HISTORY_SENT)
    .map((m) => ({
      role: m.role,
      text: `${m.photo || m.hasPhoto ? "[pack photo] " : ""}${m.text || ""}`.trim().slice(0, HISTORY_CHARS),
    }));
}

function store() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

function loadHistory() {
  try {
    const saved = JSON.parse(store()?.getItem(HISTORY_KEY) || "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

function sessionId() {
  const s = store();
  let id = s?.getItem(SESSION_KEY);
  if (!id) {
    id = globalThis.crypto?.randomUUID?.() || `s${Date.now()}${Math.random().toString(16).slice(2)}`;
    s?.setItem(SESSION_KEY, id);
  }
  return id;
}

const ARABIC = /[؀-ۿ]/;

// One paragraph per line, each with its own direction, so English and Urdu lines read correctly in either UI.
function Lines({ text }) {
  return text.split("\n").map((line, i) =>
    line.trim() ? (
      <p key={i} dir="auto" className={ARABIC.test(line) ? "urdu text-base leading-loose" : ""}>
        {line}
      </p>
    ) : (
      <div key={i} className="h-2" aria-hidden="true" />
    ),
  );
}

export default function ChatAssistant({ checkId = null, colour = null, demo = false, demoCheck = null }) {
  const { lang, t } = useLang();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState(loadHistory);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null); // { message, retry }
  const [photoCheck, setPhotoCheck] = useState(null); // a check made from a photo sent in the chat
  const [attachment, setAttachment] = useState(null); // { file, url, sending } waiting above the text box
  const urls = useRef([]); // object URLs of photos shown in this tab, freed when the chat goes away
  const input = useRef(null);
  const fileInput = useRef(null);
  const list = useRef(null);
  const launcher = useRef(null);

  // A new result on screen: talk about that one again.
  useEffect(() => setPhotoCheck(null), [checkId]);
  const activeCheck = photoCheck ?? checkId;

  useEffect(() => {
    if (messages.length) store()?.setItem(HISTORY_KEY, JSON.stringify(messages.slice(-MAX_MESSAGES).map(forStorage)));
    else store()?.removeItem(HISTORY_KEY);
  }, [messages]);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(() => () => urls.current.forEach((u) => URL.revokeObjectURL(u)), []);

  useEffect(() => {
    list.current?.scrollTo?.({ top: list.current.scrollHeight });
  }, [messages, busy, open]);

  const add = (...m) => setMessages((all) => [...all, ...m].slice(-MAX_MESSAGES));

  function close() {
    setOpen(false);
    setTimeout(() => launcher.current?.focus(), 0); // the launcher is back after this render
  }

  function errorText(res) {
    if (res.error === "network") return t("chat.errNetwork");
    if (res.error === "too_soon") return t("chat.errBusy");
    return res.detail || t("chat.errOther");
  }

  async function run(request, onDone) {
    setBusy(true);
    setError(null);
    const res = await request();
    setBusy(false);
    if (res.error) {
      setError({ message: errorText(res), retry: () => run(request, onDone) });
      return;
    }
    onDone(res);
  }

  // Chips and typed text go the same way. With a photo attached, photo + text are one message.
  function send(raw) {
    const message = (raw ?? text).trim().slice(0, MAX_LEN);
    const photo = attachment;
    if ((!message && !photo) || busy) return;
    const history = recentHistory(messages);
    setText("");
    add({ role: "user", text: message, ...(photo ? { photo: photo.url } : {}) });
    if (demo) {
      setAttachment(null);
      add({ role: "bot", text: photo ? demoPhotoReply(lang) : demoReply(demoCheck, message, lang) });
      return;
    }
    if (!photo) {
      run(
        () => chatAsk({ sessionId: sessionId(), checkId: activeCheck, message, lang, history }),
        (res) => add({ role: "bot", text: res.reply }),
      );
      return;
    }
    setAttachment({ ...photo, sending: true });
    run(
      () => chatPhoto({ sessionId: sessionId(), checkId: activeCheck, file: photo.file, message, lang, history }),
      (res) => {
        if (res.check_id != null && res.check_id !== activeCheck) {
          setPhotoCheck(res.check_id);
          add({ role: "note", text: t("chat.newCheck") });
        }
        add({ role: "bot", text: res.reply });
      },
    ).then(() => setAttachment((a) => (a && a.url === photo.url ? null : a)));
  }

  // Choosing a photo only attaches it: nothing is sent until Send.
  function attach(file) {
    if (fileInput.current) fileInput.current.value = "";
    if (!file || busy) return;
    if (!PHOTO_TYPES.includes(file.type)) return setError({ message: t("chat.errType") });
    if (file.size > MAX_PHOTO) return setError({ message: t("chat.errBig") });
    setError(null);
    const url = URL.createObjectURL(file);
    urls.current.push(url);
    setAttachment({ file, url, sending: false });
    input.current?.focus();
  }

  function clear() {
    setMessages([]);
    setAttachment(null);
    setError(null);
    store()?.removeItem(HISTORY_KEY);
  }

  const chips = [
    colour ? t("chat.chipWhy", { c: colour }) : t("chat.chipWhyAny"),
    t("chat.chipMatch"),
    t("chat.chipExpiry"),
  ];

  return (
    <div className="no-print">
      {!open && (
        <button
          ref={launcher}
          type="button"
          onClick={() => setOpen(true)}
          aria-label={t("chat.open")}
          aria-expanded="false"
          className="chat-launch fixed bottom-4 end-4 z-40 flex h-14 w-14 items-center justify-center rounded-full bg-primary text-white shadow-lg hover:bg-primary-hover focus:outline-none focus-visible:ring-4 focus-visible:ring-link/40 sm:bottom-6 sm:end-6"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="2">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 5h16v11H9l-5 4V5z" />
          </svg>
        </button>
      )}

      {open && (
        <section
          role="dialog"
          aria-modal="false"
          aria-labelledby="chat-title"
          onKeyDown={(e) => e.key === "Escape" && close()}
          className="chat-pop fixed inset-x-2 bottom-2 z-50 flex max-h-[85vh] flex-col overflow-hidden rounded-lg border border-border bg-card shadow-lg sm:inset-x-auto sm:bottom-6 sm:end-6 sm:w-[25rem] sm:max-h-[min(40rem,80vh)]"
        >
          <header className="flex items-start gap-2 border-b border-border bg-primary px-4 py-3 text-white">
            <div className="min-w-0 flex-1">
              <h2 id="chat-title" className="font-semibold">{t("chat.title")}</h2>
              <p className="text-sm text-soft">{demo ? t("chat.demoNote") : t("chat.subtitle")}</p>
            </div>
            <button type="button" onClick={clear} className="rounded px-2 py-1 text-sm text-soft underline-offset-2 hover:underline">
              {t("chat.clear")}
            </button>
            <button type="button" onClick={close} aria-label={t("chat.close")} className="rounded px-2 text-xl leading-none hover:bg-white/10">
              ×
            </button>
          </header>

          <div ref={list} className="flex-1 space-y-3 overflow-y-auto bg-bg px-3 py-3" aria-live="polite" data-testid="chat-log">
            {!messages.length && <p className="rounded-lg bg-card px-3 py-2 text-sm text-muted">{t("chat.welcome")}</p>}
            {messages.map((m, i) =>
              m.role === "note" ? (
                <p key={i} className="text-center text-xs text-muted">{m.text}</p>
              ) : (
                <div
                  key={i}
                  data-role={m.role}
                  className={
                    "max-w-[88%] rounded-lg px-3 py-2 text-sm " +
                    (m.role === "user" ? "ms-auto bg-primary text-white" : "me-auto border border-border bg-card text-text")
                  }
                >
                  <span className="sr-only">{m.role === "user" ? t("chat.you") : t("chat.bot")}: </span>
                  {m.photo && (
                    <img src={m.photo} alt={t("chat.photoAlt")} className="mb-1.5 max-h-40 w-auto rounded-md border border-white/40 object-cover" />
                  )}
                  {!m.photo && m.hasPhoto && (
                    <p className="mb-1 text-xs opacity-80">📷 {t("chat.photoLabel")}</p>
                  )}
                  {m.text && <Lines text={m.text} />}
                </div>
              ),
            )}
            {busy && (
              <div role="status" aria-label={t("chat.typing")} className="me-auto flex w-16 items-center justify-center gap-1 rounded-lg border border-border bg-card py-3">
                {[0, 150, 300].map((d) => (
                  <span key={d} className="h-2 w-2 rounded-full bg-muted motion-safe:animate-bounce" style={{ animationDelay: `${d}ms` }} />
                ))}
              </div>
            )}
            {error && (
              <div role="alert" className="rounded-lg border border-red/40 bg-red-wash px-3 py-2 text-sm text-red">
                <p>{error.message}</p>
                {error.retry && (
                  <button type="button" onClick={error.retry} className="mt-1 font-semibold underline">
                    {t("chat.retry")}
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-2 border-t border-border px-3 pt-2" role="group" aria-label={t("chat.chips")}>
            {chips.map((c) => (
              <button
                key={c}
                type="button"
                disabled={busy}
                onClick={() => send(c)}
                className="rounded-full border border-primary px-3 py-1 text-xs font-semibold text-primary hover:bg-soft disabled:opacity-50"
              >
                {c}
              </button>
            ))}
          </div>

          {attachment && (
            <div className="flex items-center gap-3 px-3 pt-2" data-testid="chat-attachment">
              <div className="relative">
                <img src={attachment.url} alt={t("chat.photoAlt")} className="h-16 w-16 rounded-md border border-border object-cover" />
                {attachment.sending && (
                  <span role="status" aria-label={t("chat.sendingPhoto")} className="absolute inset-0 flex items-center justify-center rounded-md bg-card/70">
                    <span className="spin h-6 w-6 rounded-full border-2 border-primary border-t-transparent" />
                  </span>
                )}
                {!attachment.sending && (
                  <button
                    type="button"
                    onClick={() => setAttachment(null)}
                    aria-label={t("chat.removePhoto")}
                    className="absolute -end-2 -top-2 flex h-6 w-6 items-center justify-center rounded-full border border-border bg-card text-sm leading-none text-text shadow hover:border-red hover:text-red"
                  >
                    ×
                  </button>
                )}
              </div>
              <p className="text-xs text-muted">{attachment.sending ? t("chat.sendingPhoto") : t("chat.attached")}</p>
            </div>
          )}

          <form
            className="flex items-end gap-2 px-3 py-3"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <input
              ref={fileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              data-testid="chat-photo-input"
              onChange={(e) => attach(e.target.files?.[0])}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => fileInput.current?.click()}
              aria-label={t("chat.photo")}
              title={t("chat.photo")}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-border text-primary hover:border-primary disabled:opacity-50"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                <path strokeLinejoin="round" d="M3 8h4l2-3h6l2 3h4v11H3z" />
                <circle cx="12" cy="13" r="3.5" />
              </svg>
            </button>
            <label className="sr-only" htmlFor="chat-input">{t("chat.placeholder")}</label>
            <textarea
              id="chat-input"
              ref={input}
              rows={1}
              maxLength={MAX_LEN}
              value={text}
              dir="auto"
              placeholder={attachment ? t("chat.placeholderPhoto") : t("chat.placeholder")}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
              className="max-h-28 min-h-10 flex-1 resize-none rounded-lg border border-border bg-white px-3 py-2 text-sm focus:border-link focus:outline-none focus:ring-2 focus:ring-link/30"
            />
            <button
              type="submit"
              disabled={busy || (!text.trim() && !attachment)}
              className="h-10 shrink-0 rounded-lg bg-primary px-4 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
            >
              {t("chat.send")}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
