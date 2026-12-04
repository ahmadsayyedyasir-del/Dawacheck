import { useState } from "react";
import { approveDiscovery, deferDiscovery, getDiscovery, rejectDiscovery, saveDiscoveryDraft } from "../api.js";
import friendlyError from "./friendlyError.js";
import { btnDanger, btnPrimary, btnSecondary, card, input as inputBase, link } from "./ui.js";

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
  red: "border-red/40 bg-red-wash text-red",
  amber: "border-amber/50 bg-amber-wash text-amber-ink",
  grey: "border-grey/30 bg-grey-wash text-grey",
};
const SOURCE = { seed: "built in", import: "imported", manual: "added here", drap_review: "approved here" };
const input = inputBase.replace("text-base", "text-sm").replace("py-2", "py-1.5");
const label = "text-sm font-medium text-muted";

export function Pill({ table, value }) {
  const [tone, text] = table[value] || ["amber", value];
  return <span className={`inline-block rounded-md border px-2 py-0.5 text-xs font-semibold ${TONE[tone]}`}>{text}</span>;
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
  added: Boolean(p.added), // typed in by the reviewer, so it can be removed again
});
const splitBatches = (text) =>
  text
    .split(/[,\n]/)
    .map((b) => b.trim())
    .filter(Boolean);
const fromRow = (r) => ({
  product_name: r.product_name.trim(),
  generic_name: r.generic_name.trim() || null,
  manufacturer: r.manufacturer.trim() || null,
  classification: r.classification,
  reason: r.reason.trim(),
  batch_nos: splitBatches(r.batches),
  include: r.include,
});

// What we can see is missing before asking the backend (which checks everything again).
function problemsBefore(kind, rows) {
  if (rows.length === 0) return ["No product yet. Press \"Add product\" and copy its details from the DRAP page or PDF."];
  if (kind === "draft") return [];
  const included = rows.map((r, i) => [r, i + 1]).filter(([r]) => r.include);
  if (included.length === 0) return ["Tick \"Save this product's batches\" for at least one product."];
  const found = [];
  for (const [r, n] of included) {
    if (!r.product_name.trim()) found.push(`Product ${n}: add the product name.`);
    if (splitBatches(r.batches).length === 0) found.push(`Product ${n}: add at least one batch number.`);
  }
  return found;
}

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
  const bar = d.changed_after_review ? "border-l-red" : open ? "border-l-amber" : "border-l-grey";

  function edit(i, name, value) {
    setRows(rows.map((r, j) => (j === i ? { ...r, [name]: value } : r)));
  }
  function addProduct() {
    setRows([...rows, toRow({ classification: d.classification, added: true })]);
    setMessage(null);
  }
  function removeProduct(i) {
    setRows(rows.filter((_, j) => j !== i));
  }

  async function act(kind, call, done) {
    const found = problemsBefore(kind, rows);
    if (kind !== "reject" && kind !== "defer" && found.length) return setMessage({ tone: "red", text: found.join(" ") });
    setBusy(kind);
    setMessage(null);
    const res = await call();
    setBusy("");
    if (res.error) return setMessage({ tone: "red", text: friendlyError(res.detail) });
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
    <article className={`${card} border-l-[6px] ${bar}`} aria-label={`DRAP notice ${d.alert_no || d.title}`}>
      <header className="px-4 pt-4 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <Pill table={REVIEW} value={d.review_status} />
          <Pill table={EXTRACTION} value={d.extraction_status} />
          {d.changed_after_review && (
            <span className="rounded-md border border-red bg-red px-2 py-0.5 text-xs font-semibold text-white">
              Changed on DRAP after it was reviewed
            </span>
          )}
        </div>
        <h3 className="mt-2 text-lg font-semibold leading-snug">
          <a href={d.source_url} target="_blank" rel="noreferrer" className="hover:text-primary-hover hover:underline">
            {d.title}
          </a>
        </h3>
        <p className="mt-1 text-sm text-muted">
          {[
            d.alert_no && ["Alert ", d.alert_no],
            d.drap_ref && ["DRAP ref. ", d.drap_ref],
            d.action_date && ["action date ", d.action_date, false],
            d.published_on && ["published ", d.published_on, false],
            ["found ", `${d.discovered_at.slice(0, 10)} via ${d.found_via.join(", ")}`, false],
          ]
            .filter(Boolean)
            .map(([pre, value, mono = true], i) => (
              <span key={i}>
                {i > 0 && " · "}
                {pre}
                <span className={mono ? "font-mono text-text" : ""}>{value}</span>
              </span>
            ))}
        </p>
        <p className="mt-2 flex flex-wrap gap-x-4 text-sm">
          <a href={d.source_url} target="_blank" rel="noreferrer" className={link}>
            Open the DRAP page
          </a>
          {d.pdf_url && (
            <a href={d.pdf_url} target="_blank" rel="noreferrer" className={link}>
              Open the DRAP PDF
            </a>
          )}
        </p>
      </header>

      {reviewable && d.pdf_check && (
        <p className="mx-4 mt-3 text-sm sm:mx-5">
          <span className="font-semibold">PDF check: </span>
          {d.pdf_check.status === "read"
            ? `the PDF lists ${d.pdf_check.batch_nos.length ? d.pdf_check.batch_nos.join(", ") : "no readable batch"}` +
              (d.pdf_check.unreadable.length ? ` and an unreadable batch (${d.pdf_check.unreadable.join(", ")})` : "")
            : `not used (${d.pdf_check.detail || d.pdf_check.status})`}
        </p>
      )}

      {allIssues.length > 0 && (
        <div className="mx-4 mt-3 rounded-lg border border-l-[6px] border-amber/50 border-l-amber bg-amber-wash px-3 py-2 text-sm sm:mx-5">
          <p className="font-semibold text-amber-ink">Check these before approving:</p>
          <ul className="mt-1 list-disc pl-5">
            {allIssues.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      {reviewable ? (
        <div className="space-y-3 px-4 py-4 sm:px-5">
          {rows.length === 0 && (
            <div className="rounded-lg border border-dashed border-border bg-bg px-4 py-4 text-sm">
              <p className="font-semibold">No product was read from this page.</p>
              <p className="mt-0.5 text-muted">
                Open the DRAP page or PDF and add each product with its batch numbers, exactly as printed.
              </p>
            </div>
          )}
          {rows.map((r, i) => (
            <fieldset key={i} className="rounded-lg border border-border bg-card p-3 sm:p-4" disabled={!open}>
              <legend className="px-1 text-sm font-semibold text-muted">
                Product {i + 1}
                {r.added && " · added by you"}
              </legend>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="flex items-center gap-2 text-sm font-semibold">
                  <input type="checkbox" className="size-4 accent-primary" checked={r.include}
                    onChange={(e) => edit(i, "include", e.target.checked)} />
                  Save this product's batches
                </label>
                {r.added && open && (
                  <button type="button" onClick={() => removeProduct(i)} className="text-sm text-red underline">
                    Remove product {i + 1}
                  </button>
                )}
              </div>
              <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className={label}>
                  Product name
                  <input className={input} value={r.product_name}
                    onChange={(e) => edit(i, "product_name", e.target.value)} />
                </label>
                <label className={label}>
                  Batch numbers (comma-separated)
                  <input className={input + " font-mono font-semibold"} value={r.batches}
                    onChange={(e) => edit(i, "batches", e.target.value)} />
                </label>
                <label className={label}>
                  Generic name
                  <input className={input} value={r.generic_name}
                    onChange={(e) => edit(i, "generic_name", e.target.value)} />
                </label>
                <label className={label}>
                  Manufacturer
                  <input className={input} value={r.manufacturer}
                    onChange={(e) => edit(i, "manufacturer", e.target.value)} />
                </label>
                <label className={label}>
                  Classification
                  <select className={input} value={r.classification}
                    onChange={(e) => edit(i, "classification", e.target.value)}>
                    {CLASSES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label className={label}>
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
                <p className="mt-2 text-sm text-muted">
                  Already saved as "{r.saved.product_name}" ({SOURCE[r.saved.source] || r.saved.source}
                  {r.saved.verified_on ? `, checked ${r.saved.verified_on}` : ""}) with batches{" "}
                  <span className="font-mono">{r.saved.batch_nos.join(", ")}</span>
                  {r.saved.same_batches ? ": the same." : ": DIFFERENT from what DRAP shows now."}
                </p>
              )}
            </fieldset>
          ))}

          {open && (
            <button type="button" onClick={addProduct} disabled={!!busy} className={btnSecondary}>
              {rows.length === 0 ? "Add product" : "Add another product"}
            </button>
          )}

          {open && (
            <div className="space-y-3 rounded-lg border border-border bg-bg p-3 sm:p-4">
              <label className="flex items-start gap-2 text-sm font-semibold">
                <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={checked}
                  onChange={(e) => setChecked(e.target.checked)} />
                I opened the DRAP page or PDF and compared every batch number above with it.
              </label>
              <label className={`block ${label}`}>
                Note (optional)
                <input className={input} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. batch read from the PDF" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={approve} disabled={!checked || !!busy} className={btnPrimary}>
                  {busy === "approve" ? "Approving…" : "Approve and use for batch checks"}
                </button>
                <button type="button" onClick={saveDraft} disabled={!!busy} className={btnSecondary}>
                  Save edits
                </button>
                <button type="button" onClick={defer} disabled={!!busy} className={btnSecondary}>
                  Keep pending
                </button>
              </div>
              <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
                <label className={`grow ${label}`}>
                  Reason to reject
                  <input className={input} value={rejectReason} onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="e.g. veterinary product, not relevant" />
                </label>
                <button type="button" onClick={reject} disabled={!!busy} className={btnDanger}>
                  Reject
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <p className="px-4 py-4 text-sm text-muted sm:px-5">
          {d.problem || "A safety communication about a medicine."} It has no batch numbers, so it is not used to
          check packs.
        </p>
      )}

      {(d.review_note || d.reviewed_at) && (
        <p className="px-4 text-sm text-muted sm:px-5">
          {d.reviewed_at && `Reviewed ${d.reviewed_at.replace("T", " ").slice(0, 16)} UTC. `}
          {d.review_note}
        </p>
      )}
      {message && (
        <p
          role="status"
          className={
            "mx-4 mt-2 rounded-lg border px-3 py-2 text-sm font-semibold sm:mx-5 " +
            (message.tone === "red" ? "border-red/40 bg-red-wash text-red" : "border-border bg-bg text-text")
          }
        >
          {message.text}
        </p>
      )}
      <div className="px-4 pb-4 pt-2 sm:px-5">
        <button type="button" onClick={toggleHistory} className="text-sm font-medium text-link underline">
          {history ? "Hide history" : "Show history"}
        </button>
        {history && (
          <ol className="mt-1 space-y-0.5 text-sm text-muted">
            {history.map((e) => (
              <li key={e.id}>
                <span className="font-mono">{e.at.replace("T", " ").slice(0, 16)}</span> · {e.event.replaceAll("_", " ")}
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
