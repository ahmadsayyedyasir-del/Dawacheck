import StatusBadge from "./StatusBadge.jsx";

// One medicine pack: what Gemini read, and what Python decided about batch and expiry (with Python's reasons).
// `status` / `reason` are an extra line-level status for the pack (NOT_ON_PRESCRIPTION); `nested` drops the frame.
export default function ResultCard({ pack, status, reason, nested = false }) {
  const name = pack.brand_name || pack.generic_name;
  const title = name ? withStrength(name, pack.strength) : "Name not readable";
  const sub = [pack.brand_name && pack.generic_name, pack.dosage_form].filter(Boolean).join(", ");
  const showsAlert = pack.alert && (pack.alert_status === "ALERT_MATCH" || pack.alert_status === "POSSIBLE_MATCH");
  const confidence = Math.round((pack.confidence || 0) * 100);

  return (
    <article className={nested ? "overflow-hidden rounded-md border border-rule" : "overflow-hidden rounded-lg border border-rule bg-sheet"}>
      <header className="px-4 pt-4 pb-3">
        <p className="text-xs text-ink-soft">
          Photo {pack.image_index + 1} · read with {confidence}% confidence
        </p>
        <h3 className="font-print text-2xl font-bold leading-tight break-words">{title}</h3>
        {sub && <p className="text-sm text-ink-soft">{sub}</p>}
        {(pack.manufacturer || pack.reg_no) && (
          <p className="text-sm text-ink-soft">
            {[pack.manufacturer, pack.reg_no && `Reg. No. ${pack.reg_no}`].filter(Boolean).join(" · ")}
          </p>
        )}
      </header>

      <dl className="foil grid grid-cols-2 gap-x-4 px-4 py-2.5">
        <div>
          <dt className="text-xs text-ink-soft">Batch</dt>
          <dd className="break-words text-xl font-semibold tracking-wide">{pack.batch_no || "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-ink-soft">Expiry</dt>
          <dd className="break-words text-xl font-semibold tracking-wide">{pack.exp_raw || "—"}</dd>
        </div>
      </dl>

      <div className="space-y-3 px-4 py-4">
        <div className="flex flex-wrap gap-2">
          {status && <StatusBadge status={status} />}
          <StatusBadge status={pack.alert_status} />
          <StatusBadge status={pack.expiry_status} />
        </div>
        {reason && <p className="text-sm">{reason}</p>}

        {showsAlert && (
          <div
            className={
              "rounded-md border-l-4 px-3 py-2 text-sm " +
              (pack.alert_status === "ALERT_MATCH" ? "border-red bg-red-wash" : "border-amber bg-amber-wash")
            }
          >
            <p className="font-semibold">
              {pack.alert_status === "ALERT_MATCH" ? "Listed in " : "Recheck the batch number against "}
              <a href={pack.alert.source_url} target="_blank" rel="noreferrer" className="underline">
                DRAP alert {pack.alert.alert_no}
              </a>
              {pack.alert.alert_date ? ` (${pack.alert.alert_date})` : ""}
            </p>
            <p className="mt-1">
              {pack.alert.product_name}: {pack.alert.reason}
            </p>
            <p className="mt-1 font-semibold">Do not use it until a pharmacist has checked it.</p>
            {pack.alert.verified_on && (
              <p className="mt-1 text-xs text-ink-soft">
                Alert batches checked by a person against DRAP on {pack.alert.verified_on}
                {pack.alert.source === "drap_review" ? " (found on dra.gov.pk, then approved)" : ""}.
              </p>
            )}
            <a href={pack.alert.source_url} target="_blank" rel="noreferrer" className="mt-1 inline-block break-all underline">
              Open the DRAP page
            </a>
          </div>
        )}

        {pack.alert_note && <Why label="Batch check">{pack.alert_note}</Why>}
        {pack.alert_status === "NO_ALERT_FOUND" && !(pack.alert_note || "").includes("does not mean") && (
          <p className="text-sm font-semibold text-ink">
            This does not mean the medicine is safe. We only check the DRAP alerts saved in this app.
          </p>
        )}
        {pack.alert_status === "UNREADABLE" && !pack.alert_note && (
          <p className="text-sm text-ink-soft">We could not read the batch clearly. Retake the photo or ask a pharmacist.</p>
        )}

        {pack.expiry_note ? (
          <Why label="Expiry check">{pack.expiry_note}</Why>
        ) : (
          pack.exp_date && pack.expiry_status !== "UNKNOWN" && <p className="text-sm text-ink-soft">Read as {pack.exp_date}.</p>
        )}

        {pack.legibility !== "clear" && <p className="text-sm text-amber">Some text on this pack was hard to read.</p>}
        {pack.has_2d_barcode && (
          <p className="rounded border border-rule px-3 py-2 text-sm">
            This pack has a 2D barcode. Also scan in Mehfooz Dawa.
          </p>
        )}
      </div>
    </article>
  );
}

// "Syp X 2.5mg/5ml" + "2.5mg/5ml" -> shown once.
function withStrength(name, strength) {
  const flat = (v) => (v || "").toLowerCase().replace(/\s+/g, "");
  return strength && !flat(name).includes(flat(strength)) ? `${name} ${strength}` : name;
}

function Why({ label, children }) {
  return (
    <p className="text-sm">
      <span className="font-semibold">{label}: </span>
      <span className="text-ink-soft">{children}</span>
    </p>
  );
}

// One prescription line after compare: its status and why, the schedule (Urdu RTL, English under it), the pack.
export function RxLineCard({ line, result, pack }) {
  const title = withStrength(line.drug_text, line.strength);
  return (
    <article className="overflow-hidden rounded-lg border border-rule bg-sheet">
      <header className="px-4 pt-4 pb-3">
        <p className="text-xs text-ink-soft">
          Prescription line {line.line_no}
          {line.edited && " · edited by you"}
        </p>
        <h3 className="font-print text-2xl font-bold leading-tight break-words">{title}</h3>
        <p className="text-sm text-ink-soft">
          {[line.frequency_raw, line.duration_raw, line.notes].filter(Boolean).join(" · ") || "No dose written"}
        </p>
        <div className="mt-3">
          <StatusBadge status={result.status} />
        </div>
        {result.reason && (
          <p className="mt-2 text-sm">
            <span className="font-semibold">Why: </span>
            {result.reason}
          </p>
        )}
      </header>

      <div className="border-t border-rule px-4 py-3">
        <p className="text-xs text-ink-soft">How to take it, as prescribed</p>
        <p lang="ur" dir="rtl" className="urdu whitespace-pre-line text-lg">{result.schedule_ur}</p>
        <p className="mt-1 whitespace-pre-line text-sm text-ink-soft">{result.schedule_en}</p>
      </div>

      <div className="px-4 pb-4">
        {pack ? (
          <>
            <p className="mb-2 text-xs text-ink-soft">Pack it was matched with</p>
            <ResultCard pack={pack} nested />
          </>
        ) : (
          <p className="text-sm text-ink-soft">No pack photo matched this line.</p>
        )}
      </div>
    </article>
  );
}
