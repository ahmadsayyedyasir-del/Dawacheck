import { Mono, useLang, En } from "../i18n/lang.jsx";
import { NOT_SAFE_SENTENCE } from "./ResultCard.jsx";

// Timings of the reveal, shared with ScanReveal (the CSS print animation is 2.2 s).
export const PRINT_MS = 2200;
export const STAMP_MS = 420;

const STAMP_INK = { red: "text-red border-red", amber: "text-amber-ink border-amber-ink", grey: "text-grey border-grey" };

// A rubber stamp. Text always says what needs attention; there is no approved/positive stamp.
export function Stamp({ stamp, tone, animate = false, delayMs = 0 }) {
  const { t } = useLang();
  return (
    <div
      role="img"
      aria-label={t(`stamp.${stamp}`)}
      data-stamp={stamp}
      style={{ "--stamp-rot": "-8deg", transform: "rotate(-8deg)", animationDelay: animate ? `${delayMs}ms` : undefined }}
      className={
        "pointer-events-none inline-block rounded-md border-[3px] bg-white/70 p-1 mix-blend-multiply " +
        STAMP_INK[tone] +
        (animate ? " stamp-land" : "")
      }
    >
      <span className="block rounded-sm border px-3 py-1 text-center text-xl font-bold tracking-[0.12em] whitespace-nowrap sm:text-2xl">
        {t(`stamp.${stamp}`)}
      </span>
    </div>
  );
}

// The thermal-printer slip: one medicine, its batch and expiry as printed, the DRAP alert, "Why:" and the
// Urdu schedule line. Monospace, like a chemist's receipt. `printing`: play the print and stamp animation.
export default function PharmacySlip({ slip, printing = false, stamped = true }) {
  const { t } = useLang();
  const row = (label, value) => (
    <div className="flex items-baseline justify-between gap-4 border-b border-dashed border-border py-1.5">
      <span className="text-muted">{label}</span>
      <span className="text-end font-semibold">{value}</span>
    </div>
  );

  return (
    <div className="relative mx-auto w-full max-w-md">
      <div className="h-2 rounded-t-sm bg-scan-line" aria-hidden="true" />
      <article
        aria-label={t("slip.head")}
        className={"slip-edge relative bg-white px-5 pb-24 pt-4 text-sm text-text sm:text-base " + (printing ? "slip-print" : "")}
      >
        <p className="flex justify-between border-b border-text pb-2 font-mono text-xs text-muted">
          <span>{t("slip.head")}</span>
          <Mono>DRAP CHECK</Mono>
        </p>

        <p className="mt-3 break-words font-mono text-xl font-semibold">
          {slip.name ? <Mono>{slip.name}</Mono> : <span className="text-muted">{t("card.noName")}</span>}
        </p>

        <div className="mt-2 font-mono">
          {row(t("slip.batch"), slip.batch ? <Mono>{slip.batch}</Mono> : <span className="text-amber-ink">{t("slip.notRead")}</span>)}
          {row(t("slip.expiry"), slip.expiry ? <Mono>{slip.expiry}</Mono> : <span className="text-amber-ink">{t("slip.notRead")}</span>)}
          {row(
            t("slip.alert"),
            slip.alert ? (
              <a href={slip.alert.source_url} target="_blank" rel="noreferrer" className="text-red underline underline-offset-2">
                <Mono>No. {slip.alert.alert_no}</Mono>
              </a>
            ) : (
              <span className="font-normal text-muted">{t("slip.none")}</span>
            ),
          )}
        </div>

        {slip.why && (
          <p className="mt-3 font-mono text-sm leading-relaxed">
            <span className="font-semibold">{t("slip.why")} </span>
            <En>{slip.why}</En>
          </p>
        )}
        {slip.noAlertFound && (
          <p className="mt-2 font-semibold">
            <En>{NOT_SAFE_SENTENCE}</En>
          </p>
        )}
        {slip.urdu && (
          <p lang="ur" dir="rtl" className="urdu mt-3 whitespace-pre-line border-t border-dashed border-border pt-2 text-lg">
            {slip.urdu}
          </p>
        )}

        {stamped && (
          <div className="absolute bottom-7 end-5 sm:end-7">
            <Stamp stamp={slip.stamp} tone={slip.tone} animate={printing} delayMs={PRINT_MS} />
          </div>
        )}
      </article>
    </div>
  );
}
