import StatusBadge, { BAR, worstTone } from "./StatusBadge.jsx";
import Disclaimer from "./Disclaimer.jsx";
import { link } from "./ui.js";
import { En, Mono, useLang } from "../i18n/lang.jsx";
import { withoutNotSafe, withStrength } from "./slip.js";

// DRAP's list of recall alerts: linked from every slip that has no alert of its own.
export const DRAP_ALERTS_URL = "https://www.dra.gov.pk/category/safety_info/product_recalls/recall_alerts/";

// SPEC safety rule 2: shown on every NO_ALERT_FOUND pack, always, as its own line.
export const NOT_SAFE_SENTENCE = "This does not mean the medicine is safe.";

// The sentence, plus its Urdu meaning when the page is in Urdu. The English sentence is always shown.
export function NotSafe({ className = "font-semibold" }) {
  const { t, lang } = useLang();
  return (
    <p className={className}>
      <En className="block">{NOT_SAFE_SENTENCE}</En>
      {/* Its own line: inline, the RTL Urdu and the LTR English interleave when the line wraps. */}
      {lang === "ur" && <span lang="ur" dir="rtl" className="urdu block">{t("card.notSafeUr")}</span>}
    </p>
  );
}

// The pack photo next to a slip. Only the photo: no boxes are drawn, because the API returns no coordinates.
export function PackThumb({ src, name, className = "w-24 sm:w-28" }) {
  const { t } = useLang();
  if (!src) return null;
  return (
    <img
      src={src}
      alt={t("card.thumb", { name: name || "pack" })}
      className={`${className} shrink-0 rounded-md border border-border bg-bg object-contain aspect-[3/2]`}
    />
  );
}

// One medicine pack, printed like a pharmacy slip: a status bar at the start, the title, "Why:" in plain words,
// the batch and expiry as printed, and the DRAP link. Python decided every status and reason; we only show them.
// `status` / `reason`: an extra line-level status (NOT_ON_PRESCRIPTION). `nested`: inside a prescription slip.
// `photo`: URL of the pack photo, shown beside the title.
export default function ResultCard({ pack, status, reason, nested = false, photo }) {
  const { t } = useLang();
  const name = pack.brand_name || pack.generic_name;
  const title = name ? withStrength(name, pack.strength) : t("card.noName");
  const sub = [pack.brand_name && pack.generic_name, pack.dosage_form].filter(Boolean).join(", ");
  const showsAlert = pack.alert && (pack.alert_status === "ALERT_MATCH" || pack.alert_status === "POSSIBLE_MATCH");
  const confidence = Math.round((pack.confidence || 0) * 100);
  const tone = worstTone([status, pack.alert_status, pack.expiry_status]);
  const Title = nested ? "h4" : "h3";

  const why = [];
  if (reason) why.push(["", reason]);
  const batchNote = withoutNotSafe(pack.alert_note);
  if (batchNote) why.push([t("card.batch"), batchNote]);
  else if (pack.alert_status === "UNREADABLE") why.push([t("card.batch"), t("card.batchUnreadable")]);
  if (pack.expiry_note) why.push([t("card.expiry"), pack.expiry_note]);
  else if (pack.exp_date && pack.expiry_status !== "UNKNOWN") why.push([t("card.expiry"), t("card.readAs", { d: pack.exp_date })]);

  return (
    <article
      className={
        "print-break-avoid overflow-hidden rounded-lg border border-border bg-card " +
        (nested ? "" : `border-s-[6px] shadow-card ${BAR[tone]}`)
      }
    >
      <header className="flex gap-4 px-4 pt-4 sm:px-5">
        <div className="min-w-0 flex-1">
          <p className="text-sm text-muted">{t("card.photo", { n: pack.image_index + 1, c: confidence })}</p>
          <Title className="mt-0.5 break-words text-xl font-semibold leading-snug sm:text-2xl">{title}</Title>
          {sub && <p className="text-muted">{sub}</p>}
          {(pack.manufacturer || pack.reg_no) && (
            <p className="text-sm text-muted">
              {pack.manufacturer}
              {pack.manufacturer && pack.reg_no && ", "}
              {pack.reg_no && (
                <>
                  Reg. No. <Mono>{pack.reg_no}</Mono>
                </>
              )}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {status && <StatusBadge status={status} />}
            <StatusBadge status={pack.alert_status} />
            <StatusBadge status={pack.expiry_status} />
          </div>
        </div>
        <PackThumb src={photo} name={title} />
      </header>

      <dl className="mx-4 mt-4 grid grid-cols-2 gap-x-4 border-y border-dashed border-border py-2.5 sm:mx-5">
        <div>
          <dt className="text-sm text-muted">{t("card.batch")}</dt>
          <dd className="break-all text-lg font-semibold">
            <Mono>{pack.batch_no || "—"}</Mono>
          </dd>
        </div>
        <div>
          <dt className="text-sm text-muted">{t("card.expiry")}</dt>
          <dd className="break-all text-lg font-semibold">
            <Mono>{pack.exp_raw || "—"}</Mono>
          </dd>
        </div>
      </dl>

      <div className="space-y-3 px-4 py-4 sm:px-5">
        {why.length > 0 && <Why items={why} />}

        {pack.alert_status === "NO_ALERT_FOUND" && (
          <div>
            <NotSafe />
            <p className="text-sm text-muted">{t("card.onlySaved")}</p>
          </div>
        )}

        {showsAlert && (
          <div
            className={
              "rounded-lg border px-3 py-2.5 " +
              (pack.alert_status === "ALERT_MATCH" ? "border-red/40 bg-red-wash" : "border-amber/50 bg-amber-wash")
            }
          >
            <p className="font-semibold">
              {pack.alert_status === "ALERT_MATCH" ? t("card.listed") : t("card.recheck")}{" "}
              <Mono>{pack.alert.alert_no}</Mono>
              {pack.alert.alert_date ? (
                <>
                  {" "}(<Mono>{pack.alert.alert_date}</Mono>)
                </>
              ) : (
                ""
              )}
            </p>
            <En as="p" className="mt-1">
              {pack.alert.product_name}: {pack.alert.reason}
            </En>
            <p className="mt-1 font-semibold">{t("card.doNotUse")}</p>
            {pack.alert.verified_on && (
              <p className="mt-1 text-sm text-muted">
                {t("card.verified", { d: pack.alert.verified_on })}
                {pack.alert.source === "drap_review" ? t("card.verifiedDrap") : ""}.
              </p>
            )}
          </div>
        )}

        {pack.legibility !== "clear" && <p className="text-amber-ink">{t("card.hardText")}</p>}
        {pack.has_2d_barcode && (
          <p className="rounded-lg border border-border bg-bg px-3 py-2 text-sm">{t("card.barcode")}</p>
        )}

        <p className="text-sm">
          {showsAlert ? (
            <a href={pack.alert.source_url} target="_blank" rel="noreferrer" className={link}>
              {t("card.openDrap")}
            </a>
          ) : (
            <a href={DRAP_ALERTS_URL} target="_blank" rel="noreferrer" className={link}>
              {t("card.drapList")}
            </a>
          )}
        </p>
      </div>

      {!nested && <Disclaimer compact />}
    </article>
  );
}

// "Why:" and Python's reasons (English, from the backend). items: [[label, text]]; an empty label prints the text alone.
export function Why({ items }) {
  const { t } = useLang();
  return (
    <div>
      <p className="font-semibold">{t("card.why")}</p>
      <ul className="mt-0.5 space-y-1">
        {items.map(([label, text], i) => (
          <li key={i} className="leading-relaxed">
            {label && <span className="font-medium">{label}: </span>}
            <En className="text-muted">{text}</En>
          </li>
        ))}
      </ul>
    </div>
  );
}

// One prescription line after compare: its status and why, the schedule (Urdu RTL, English under it), the pack.
export function RxLineCard({ line, result, pack, photo }) {
  const { t } = useLang();
  const title = withStrength(line.drug_text || t("card.lineNoName", { n: line.line_no }), line.strength);
  const tone = worstTone([result.status, pack?.alert_status, pack?.expiry_status]);
  return (
    <article className={`print-break-avoid overflow-hidden rounded-lg border border-s-[6px] border-border bg-card shadow-card ${BAR[tone]}`}>
      <header className="px-4 pt-4 sm:px-5">
        <p className="text-sm text-muted">
          {t("card.rxLine", { n: line.line_no })}
          {line.edited && `, ${t("card.editedByYou")}`}
        </p>
        <h3 className="mt-0.5 break-words text-xl font-semibold leading-snug sm:text-2xl">{title}</h3>
        <p className="text-muted">
          {[line.frequency_raw, line.duration_raw, line.notes].filter(Boolean).length ? (
            <En>{[line.frequency_raw, line.duration_raw, line.notes].filter(Boolean).join(", ")}</En>
          ) : (
            t("card.noDose")
          )}
        </p>
        <div className="mt-3">
          <StatusBadge status={result.status} pack={pack} />
        </div>
        {result.reason && (
          <div className="mt-3">
            <Why items={[["", result.reason]]} />
          </div>
        )}
      </header>

      <section className="mx-4 mt-4 rounded-lg bg-soft/50 px-3 py-2.5 sm:mx-5" aria-label={t("card.howTo")}>
        <p className="text-sm text-muted">{t("card.howTo")}</p>
        <p lang="ur" dir="rtl" className="urdu whitespace-pre-line text-lg">
          {result.schedule_ur}
        </p>
        <En as="p" className="whitespace-pre-line text-sm text-muted">
          {result.schedule_en}
        </En>
      </section>

      <div className="px-4 py-4 sm:px-5">
        {pack ? (
          <>
            <p className="mb-2 text-sm text-muted">{t("card.matched")}</p>
            <ResultCard pack={pack} nested photo={photo} />
          </>
        ) : (
          <p className="text-muted">
            {t("card.noPack")}{" "}
            <a href={DRAP_ALERTS_URL} target="_blank" rel="noreferrer" className={link}>
              {t("card.drapList")}
            </a>
          </p>
        )}
      </div>

      <Disclaimer compact />
    </article>
  );
}
