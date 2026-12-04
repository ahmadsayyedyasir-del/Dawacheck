import { useState } from "react";
import { approveDiscovery, deferDiscovery, getDiscovery, rejectDiscovery, saveDiscoveryDraft } from "../api.js";

// One DRAP notice found by "Check DRAP now": what was read from DRAP, every doubt, and the review actions.
// Nothing here is trusted until a person approves it; only then are the batches used to check medicine packs.

export const EXTRACTION = {
  complete: ["grey", "Read completely"],
  needs_review: ["amber", "Needs a careful check"],
  no_batches: ["grey", "No batch numbers (safety information)"],
  not_extracted: ["amber", "Not read yet"],
};
export const REVIEW = {
  pending: ["amber", "Waiting for review"],
  deferred: ["amber", "Kept pending"],
  approved: ["grey", "Approved: used for batch checks"],
  rejected: ["grey", "Rejected: not used"],
  already_saved: ["grey", "Already saved with the same batches"],
  not_applicable: ["grey", "Information only"],
};
const CLASSES = ["substandard", "falsified", "unregistered", "recall"];
const TONE = {
  red: "bg-red text-sheet",
  amber: "bg-amber-wash text-amber ring-1 ring-inset ring-amber/40",
  grey: "bg-grey-wash text-grey",
};
const SOURCE = { seed: "built in", import: "imported", manual: "added here", drap_review: "approved here" };
const input = "mt-1 w-full rounded-md border border-rule bg-white px-2 py-1.5 text-sm";

export function Pill({ table, value }) {
  const [tone, label] = table[value] || ["amber", value];
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold ${TONE[tone]}`}>{label}</span>;
}

// API product -> editable row (batches as one comma-separated text box).
const toRow = (p) => ({
  product_name: p.product_name || "",
  generic_name: p.generic_name || "",
  manufacturer: p.manufacturer || "",
  classification: p.classification || "recall",
  reason: p.reason || "",
  batches: (p.batch_nos || []).join(", "),
  include: p.include !== false,
  unreadable: p.unreadable_batches || [],
  issues: p.issues || [],
  saved: p.saved || null,
});
const fromRow = (r) => ({
  product_name: r.product_name.trim(),
  generic_name: r.generic_name.trim() || null,
  manufacturer: r.manufacturer.trim() || null,
  classification: r.classification,
  reason: r.reason.trim(),
  batch_nos: r.batches
    .split(/[,\n]/)
    .map((b) => b.trim())
    .filter(Boolean),
  include: r.include,
});

export default function DiscoveryCard({ item, onChanged }) {
  const [d, setD] = useState(item);
  const [rows, setRows] = useState(() => item.products.map(toRow));
  const [checked, setChecked] = useState(false);
  const [note, setNote] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState(null); // { tone, text }
  const [history, setHistory] = useState(null);

  const reviewable = d.kind === "recall" || d.kind === "rapid_alert";
  const open = reviewable && !(d.review_status === "approved" && !d.changed_after_review);
  const allIssues = [...d.issues, ...rows.flatMap((r) => r.issues)];

  function edit(i, name, value) {
    setRows(rows.map((r, j) => (j === i ? { ...r, [name]: value } : r)));
  }

  async function act(kind, call, done) {
    setBusy(kind);
    setMessage(null);
    const res = await call();
    setBusy("");
    if (res.error) return setMessage({ tone: "red", text: res.detail });
    setD(res);
    setRows(res.products.map(toRow));
    if (res.events) setHistory(res.events);
    setMessage({ tone: "grey", text: done });
    onChanged?.(res);
  }

  const approve = () =>
    act("approve", () => approveDiscovery(d.id, rows.map(fromRow), checked, note.trim() || null),
      "Approved. These batch numbers are now used when a medicine pack is checked.");
  const saveDraft = () =>
    act("draft", () => saveDiscoveryDraft(d.id, rows.map(fromRow), note.trim() || null),
      "Your corrections are saved. It is still waiting for approval.");
  const defer = () =>
    act("defer", () => deferDiscovery(d.id, note.trim() || null), "Kept pending for later.");
  function reject() {
    if (rejectReason.trim().length < 3) {
      return setMessage({ tone: "red", text: "Write why it is rejected (at least 3 characters)." });
    }
    act("reject", () => rejectDiscovery(d.id, rejectReason.trim()), "Rejected. Its batches are not used.");
  }
  async function toggleHistory() {
    if (history) return setHistory(null);
    const res = await getDiscovery(d.id);
    if (!res.error) setHistory(res.events || []);
  }

  return (
    <article className="rounded-lg border border-rule bg-sheet" aria-label={`DRAP notice ${d.alert_no || d.title}`}>
      <header className="px-4 pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <Pill table={REVIEW} value={d.review_status} />
          <Pill table={EXTRACTION} value={d.extraction_status} />
          {d.changed_after_review && (
            <span className="rounded bg-red px-2 py-0.5 text-xs font-semibold text-sheet">
              Changed on DRAP after it was reviewed
            </span>
          )}
        </div>
        <h3 className="mt-2 font-print text-lg font-bold leading-snug">
          <a href={d.source_url} target="_blank" rel="noreferrer" className="underline">
            {d.title}
          </a>
        </h3>
        <p className="mt-1 text-xs text-ink-soft">
          {[
            d.alert_no && `Alert ${d.alert_no}`,
            d.drap_ref && `DRAP ref. ${d.drap_ref}`,
            d.action_date && `action date ${d.action_date}`,
            d.published_on && `published ${d.published_on}`,
            `found ${d.discovered_at.slice(0, 10)} via ${d.found_via.join(", ")}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
        <p className="mt-1 flex flex-wrap gap-x-4 text-sm">
          <a href={d.source_url} target="_blank" rel="noreferrer" className="font-semibold underline">
            Open the DRAP page
          </a>
          {d.pdf_url && (
            <a href={d.pdf_url} target="_blank" rel="noreferrer" className="font-semibold underline">
              Open the DRAP PDF
            </a>
          )}
        </p>
      </header>

      {reviewable && d.pdf_check && (
        <p className="mx-4 mt-2 text-sm">
          <span className="font-semibold">PDF check: </span>
          {d.pdf_check.status === "read"
            ? `the PDF lists ${d.pdf_check.batch_nos.length ? d.pdf_check.batch_nos.join(", ") : "no readable batch"}` +
              (d.pdf_check.unreadable.length ? ` and an unreadable batch (${d.pdf_check.unreadable.join(", ")})` : "")
            : `not used (${d.pdf_check.detail || d.pdf_check.status})`}
        </p>
      )}

      {allIssues.length > 0 && (
        <div className="mx-4 mt-3 rounded-md border-l-4 border-amber bg-amber-wash px-3 py-2 text-sm">
          <p className="font-semibold">Check these before approving:</p>
          <ul className="mt-1 list-disc pl-5">
            {allIssues.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      {reviewable ? (
        <div className="space-y-3 px-4 py-3">
          {rows.length === 0 && (
            <p className="text-sm text-ink-soft">No product was read from this page. Add the details from the PDF.</p>
          )}
          {rows.map((r, i) => (
            <fieldset key={i} className="rounded-md border border-rule p-3" disabled={!open}>
              <legend className="px-1 text-xs text-ink-soft">Product {i + 1}</legend>
              <label className="flex items-center gap-2 text-sm font-semibold">
                <input type="checkbox" checked={r.include} onChange={(e) => edit(i, "include", e.target.checked)} />
                Save this product's batches
              </label>
              <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                <label className="text-xs font-semibold">
                  Product name
                  <input className={input} value={r.product_name}
                    onChange={(e) => edit(i, "product_name", e.target.value)} />
                </label>
                <label className="text-xs font-semibold">
                  Batch numbers (comma-separated)
                  <input className={input + " font-semibold tracking-wide"} value={r.batches}
                    onChange={(e) => edit(i, "batches", e.target.value)} />
                </label>
                <label className="text-xs font-semibold">
                  Generic name
                  <input className={input} value={r.generic_name}
                    onChange={(e) => edit(i, "generic_name", e.target.value)} />
                </label>
                <label className="text-xs font-semibold">
                  Manufacturer
                  <input className={input} value={r.manufacturer}
                    onChange={(e) => edit(i, "manufacturer", e.target.value)} />
                </label>
                <label className="text-xs font-semibold">
                  Classification
                  <select className={input} value={r.classification}
                    onChange={(e) => edit(i, "classification", e.target.value)}>
                    {CLASSES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-semibold">
                  Reason
                  <input className={input} value={r.reason} onChange={(e) => edit(i, "reason", e.target.value)} />
                </label>
              </div>
              {r.unreadable.length > 0 && (
                <p className="mt-2 text-sm text-red">
                  Printed but unreadable on DRAP: {r.unreadable.join(", ")}. Not saved; never guess it.
                </p>
              )}
              {r.saved && (
                <p className="mt-2 text-sm text-ink-soft">
                  Already saved as "{r.saved.product_name}" ({SOURCE[r.saved.source] || r.saved.source}
                  {r.saved.verified_on ? `, checked ${r.saved.verified_on}` : ""}) with batches{" "}
                  {r.saved.batch_nos.join(", ")}
                  {r.saved.same_batches ? ": the same." : ": DIFFERENT from what DRAP shows now."}
                </p>
              )}
            </fieldset>
          ))}

          {open && (
            <div className="space-y-3 rounded-md bg-foil/60 p-3">
              <label className="flex items-start gap-2 text-sm font-semibold">
                <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
                I opened the DRAP page or PDF and compared every batch number above with it.
              </label>
              <label className="block text-xs font-semibold">
                Note (optional)
                <input className={input} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. batch read from the PDF" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={approve} disabled={!checked || !!busy}
                  className="rounded-md bg-ink px-4 py-2 font-print font-bold text-sheet disabled:opacity-50">
                  {busy === "approve" ? "Approving…" : "Approve and use for batch checks"}
                </button>
                <button type="button" onClick={saveDraft} disabled={!!busy}
                  className="rounded-md border-2 border-ink px-3 py-2 font-print font-bold disabled:opacity-50">
                  Save edits
                </button>
                <button type="button" onClick={defer} disabled={!!busy}
                  className="rounded-md border-2 border-ink px-3 py-2 font-print font-bold disabled:opacity-50">
                  Keep pending
                </button>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <label className="grow text-xs font-semibold">
                  Reason to reject
                  <input className={input} value={rejectReason} onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="e.g. veterinary product, not relevant" />
                </label>
                <button type="button" onClick={reject} disabled={!!busy}
                  className="rounded-md border-2 border-red px-3 py-2 font-print font-bold text-red disabled:opacity-50">
                  Reject
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <p className="px-4 py-3 text-sm text-ink-soft">
          {d.problem || "A safety communication about a medicine."} It has no batch numbers, so it is not used to
          check packs.
        </p>
      )}

      {(d.review_note || d.reviewed_at) && (
        <p className="px-4 text-xs text-ink-soft">
          {d.reviewed_at && `Reviewed ${d.reviewed_at.replace("T", " ").slice(0, 16)} UTC. `}
          {d.review_note}
        </p>
      )}
      {message && (
        <p role="status" className={`mx-4 mt-2 text-sm font-semibold ${message.tone === "red" ? "text-red" : ""}`}>
          {message.text}
        </p>
      )}
      <div className="px-4 pb-4 pt-2">
        <button type="button" onClick={toggleHistory} className="text-xs underline">
          {history ? "Hide history" : "Show history"}
        </button>
        {history && (
          <ol className="mt-1 space-y-0.5 text-xs text-ink-soft">
            {history.map((e) => (
              <li key={e.id}>
                {e.at.replace("T", " ").slice(0, 16)} · {e.event.replaceAll("_", " ")}
                {e.detail?.batch_nos ? ` · ${e.detail.batch_nos.join(", ")}` : ""}
                {e.detail?.reason ? ` · ${e.detail.reason}` : ""}
              </li>
            ))}
          </ol>
        )}
      </div>
    </article>
  );
}
