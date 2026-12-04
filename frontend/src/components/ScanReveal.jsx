import { useEffect, useRef, useState } from "react";
import { useLang } from "../i18n/lang.jsx";
import PharmacySlip, { PRINT_MS, STAMP_MS } from "./PharmacySlip.jsx";
import { pickSlip } from "./slip.js";
import { btnOnDark } from "./ui.js";

export const SCAN_STEPS = ["rx", "batch", "drap", "urdu"];
const HOLD_MS = 1300; // the stamped slip stays on screen this long before the result opens

export function prefersReducedMotion() {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

// The dark scan panel. It only reports what really happened:
//   done:    step ids whose request has returned
//   skipped: step ids that do not apply (no prescription → no prescription reading, no Urdu schedule)
//   outcome: the finished result, or null while the requests are still running. Only then is a slip printed.
// When the slip has printed and been stamped (about 4 s), or on Skip once the result exists, onFinished() runs.
// Skip while still waiting: the animation stops, a plain progress list stays, and the result opens when ready.
export default function ScanReveal({ done = [], skipped = [], outcome = null, photos = [], sample = false, onFinished }) {
  const { t } = useLang();
  const [skippedByUser, setSkippedByUser] = useState(false);
  const [reduced] = useState(prefersReducedMotion);
  const finished = useRef(false);
  const heading = useRef(null);
  const slip = outcome ? pickSlip(outcome) : null;

  const finish = () => {
    if (finished.current) return;
    finished.current = true;
    onFinished?.();
  };

  useEffect(() => {
    heading.current?.focus();
  }, []);

  // The reveal plays only once the real result is here.
  useEffect(() => {
    if (!outcome) return undefined;
    if (skippedByUser || !slip) {
      finish();
      return undefined;
    }
    const id = setTimeout(finish, (reduced ? 0 : PRINT_MS + STAMP_MS) + HOLD_MS + (reduced ? 1200 : 0));
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [outcome, skippedByUser]);

  function skip() {
    if (outcome) finish();
    else setSkippedByUser(true);
  }

  const firstOpen = SCAN_STEPS.find((s) => !done.includes(s) && !skipped.includes(s));
  const stateOf = (id) =>
    skipped.includes(id) ? "skipped" : done.includes(id) ? "done" : id === firstOpen && !outcome ? "working" : "waiting";

  const showSlip = Boolean(outcome && slip && !skippedByUser);
  const animate = !reduced && !skippedByUser;

  return (
    <section
      aria-labelledby="scan-title"
      className="on-dark overflow-hidden rounded-lg border border-scan-line bg-scan text-soft"
    >
      <div className="grid gap-6 p-5 sm:p-7 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-10">
        <div className="flex min-h-72 items-center justify-center">
          {showSlip ? (
            <PharmacySlip slip={slip} printing={animate} />
          ) : !skippedByUser ? (
            <ScanFrame photo={photos[slip?.imageIndex ?? 0] || photos[0]} animate={animate} />
          ) : null}
        </div>

        <div className="flex flex-col">
          <div className="flex items-center justify-between gap-3">
            <h2 id="scan-title" ref={heading} tabIndex={-1} className="text-2xl font-semibold text-white focus:outline-none">
              {t("scan.title")}
            </h2>
            {sample && (
              <span className="shrink-0 rounded-md border border-soft/40 px-2 py-0.5 text-sm text-soft">{t("sample")}</span>
            )}
          </div>

          <ol className="mt-6 space-y-4" aria-live="polite">
            {SCAN_STEPS.map((id) => (
              <Step key={id} label={t(`scan.${id}`)} state={stateOf(id)} t={t} animate={animate} />
            ))}
          </ol>

          {skippedByUser && !outcome && (
            <p className="mt-6 text-soft/80" role="status">
              {t("scan.still")}
            </p>
          )}

          <div className="mt-auto flex flex-wrap gap-3 pt-8">
            {showSlip ? (
              <button type="button" onClick={finish} className={btnOnDark}>
                {t("scan.see")}
              </button>
            ) : (
              !skippedByUser && (
                <button type="button" onClick={skip} className={btnOnDark}>
                  {t("scan.skip")}
                </button>
              )
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function Step({ label, state, t, animate }) {
  const word = { done: t("scan.done"), working: t("scan.working"), waiting: t("scan.waiting"), skipped: t("scan.notNeeded") }[state];
  return (
    <li className="flex items-start gap-3" data-state={state}>
      <span aria-hidden="true" className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center">
        {state === "done" && (
          <span className={`inline-flex size-7 items-center justify-center rounded-full bg-soft text-scan ${animate ? "tick-in" : ""}`}>
            <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.4">
              <path d="M3.5 8.5l3 3 6-7" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
        )}
        {state === "working" && (
          <span className={`size-6 rounded-full border-2 border-soft/25 border-t-soft ${animate ? "spin" : ""}`} />
        )}
        {state === "waiting" && <span className="size-6 rounded-full border-2 border-soft/25" />}
        {state === "skipped" && <span className="h-0.5 w-4 bg-soft/40" />}
      </span>
      <span className={state === "waiting" || state === "skipped" ? "text-soft/55" : "text-white"}>
        <span className="block text-lg font-medium">{label}</span>
        <span className="block text-sm text-soft/70">{word}</span>
      </span>
    </li>
  );
}

// The pack photo under a moving scan line, with viewfinder corners.
function ScanFrame({ photo, animate }) {
  const { t } = useLang();
  const corner = "absolute size-6 border-soft";
  return (
    <div className="relative w-full max-w-lg">
      <div className="relative aspect-[3/2] overflow-hidden rounded-md bg-scan-line">
        {photo ? (
          <img src={photo} alt={t("scan.photoAlt")} className="size-full object-contain opacity-90" />
        ) : (
          <p className="flex size-full items-center justify-center text-soft/60">{t("scan.noPhoto")}</p>
        )}
        {animate && <span className="scan-line" aria-hidden="true" />}
      </div>
      <span aria-hidden="true" className={`${corner} -start-2 -top-2 border-s-2 border-t-2`} />
      <span aria-hidden="true" className={`${corner} -end-2 -top-2 border-e-2 border-t-2`} />
      <span aria-hidden="true" className={`${corner} -bottom-2 -start-2 border-b-2 border-s-2`} />
      <span aria-hidden="true" className={`${corner} -bottom-2 -end-2 border-b-2 border-e-2`} />
    </div>
  );
}
