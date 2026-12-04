import StatusBadge from "./StatusBadge.jsx";

// One medicine pack: what Gemini read, and what Python decided about batch and expiry.
// `status` is an extra line-level status for the pack (NOT_ON_PRESCRIPTION); `nested` drops the outer frame.
export default function ResultCard({ pack, status, nested = false }) {
  const title = [pack.brand_name, pack.strength].filter(Boolean).join(" ") || "Name not readable";
  const sub = [pack.generic_name, pack.dosage_form].filter(Boolean).join(", ");
  const showsAlert = pack.alert && (pack.alert_status === "ALERT_MATCH" || pack.alert_status === "POSSIBLE_MATCH");

  return (
    <article className={nested ? "overflow-hidden rounded-md border border-rule" : "overflow-hidden rounded-lg border border-rule bg-sheet"}>
      <header className="px-4 pt-4 pb-3">
        <p className="text-xs text-ink-soft">Photo {pack.image_index + 1}</p>
        <h3 className="font-print text-2xl font-bold leading-tight break-words">{title}</h3>
        {sub && <p className="text-sm text-ink-soft">{sub}</p>}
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

        {showsAlert && (
          <p className="text-sm">
            {pack.alert_status === "ALERT_MATCH" ? "Listed in " : "Recheck the batch number against "}
            <a href={pack.alert.source_url} target="_blank" rel="noreferrer" className="font-semibold underline">
              DRAP alert {pack.alert.alert_no}
            </a>{" "}
            ({pack.alert.classification}). Contact a pharmacist before use.
          </p>
        )}
        {pack.alert_status === "NO_ALERT_FOUND" && (
          <p className="text-sm text-ink-soft">This does not mean the medicine is safe.</p>
        )}
        {pack.alert_status === "UNREADABLE" && (
          <p className="text-sm text-ink-soft">We could not read the batch clearly. Retake the photo or ask a pharmacist.</p>
        )}
        {pack.exp_date && pack.expiry_status !== "UNKNOWN" && (
          <p className="text-sm text-ink-soft">Read as {pack.exp_date}.</p>
        )}
        {pack.legibility !== "clear" && (
          <p className="text-sm text-amber">Some text on this pack was hard to read.</p>
        )}
        {pack.has_2d_barcode && (
          <p className="rounded border border-rule px-3 py-2 text-sm">
            This pack has a 2D barcode. Also scan in Mehfooz Dawa.
          </p>
        )}
      </div>
    </article>
  );
}

// One prescription line after compare: its status, the schedule (Urdu RTL, English under it), and the paired pack.
export function RxLineCard({ line, result, pack }) {
  const title = [line.drug_text, line.strength].filter(Boolean).join(" ");
  return (
    <article className="overflow-hidden rounded-lg border border-rule bg-sheet">
      <header className="px-4 pt-4 pb-3">
        <p className="text-xs text-ink-soft">
          Prescription line {line.line_no}
          {line.edited && " · edited by you"}
        </p>
        <h3 className="font-print text-2xl font-bold leading-tight break-words">{title}</h3>
        <p className="text-sm text-ink-soft">
          {[line.frequency_raw, line.duration_raw].filter(Boolean).join(" · ") || "No dose written"}
        </p>
        <div className="mt-3">
          <StatusBadge status={result.status} />
        </div>
      </header>

      <div className="border-t border-rule px-4 py-3">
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
