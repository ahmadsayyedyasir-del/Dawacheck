import { useRef, useState } from "react";
import { importAlerts } from "../api.js";

const MAX_BYTES = 1024 * 1024;

// Import many alerts from a JSON file (same format as backend/seed/alerts.json). Adds new, updates changed.
export default function ImportAlerts({ onImported }) {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null); // { ok: bool, text }

  async function pick(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > MAX_BYTES) return setMessage({ ok: false, text: `${file.name} is larger than 1 MB.` });
    let alerts;
    try {
      const parsed = JSON.parse(await file.text());
      alerts = Array.isArray(parsed) ? parsed : parsed.alerts;
      if (!Array.isArray(alerts) || alerts.length === 0) throw new Error("no alerts");
    } catch {
      return setMessage({ ok: false, text: `${file.name} is not an alerts file: expected {"alerts": [ ... ]}.` });
    }
    setBusy(true);
    setMessage(null);
    const res = await importAlerts(alerts);
    setBusy(false);
    if (res.error) return setMessage({ ok: false, text: res.detail });
    setMessage({ ok: true, text: `Imported: ${res.added} added, ${res.updated} updated, ${res.unchanged} unchanged.` });
    onImported();
  }

  return (
    <section className="rounded-lg border border-rule bg-sheet p-4" aria-label="Import alerts">
      <h2 className="font-print text-xl font-bold">Import an alerts file</h2>
      <p className="mt-1 text-sm text-ink-soft">
        A JSON file in the same format as <code>backend/seed/alerts.json</code>. Every alert needs its dra.gov.pk
        link; nothing is saved if one alert is invalid.
      </p>
      <button
        type="button"
        onClick={() => input.current?.click()}
        disabled={busy}
        className="mt-3 rounded-md border-2 border-ink px-4 py-2 font-print font-bold disabled:opacity-60"
      >
        {busy ? "Importing…" : "Choose a JSON file"}
      </button>
      <input ref={input} type="file" accept="application/json,.json" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={pick} />
      {message && (
        <p role="status" className={"mt-2 text-sm font-semibold " + (message.ok ? "text-ink" : "text-red")}>
          {message.text}
        </p>
      )}
    </section>
  );
}
