import { useLang } from "../i18n/lang.jsx";

// Photos > Confirm prescription > Result. Vertical at the side on desktop, a row on phones.
// `current`: "photos" | "confirm" | "result". `skipConfirm`: no prescription photo, so nothing to confirm.
const STEPS = ["photos", "confirm", "result"];

export default function Stepper({ current, skipConfirm = false }) {
  const { t } = useLang();
  const at = STEPS.indexOf(current);
  return (
    <nav aria-label={t("steps.label")} className="no-print">
      <ol className="flex gap-x-5 gap-y-2 overflow-x-auto lg:flex-col lg:gap-0">
        {STEPS.map((id, i) => {
          const skipped = id === "confirm" && skipConfirm && i < at;
          const state = i === at ? "current" : i < at ? "done" : "next";
          return (
            <li key={id} className="relative flex shrink-0 items-start gap-3 lg:pb-8 lg:last:pb-0">
              {i < STEPS.length - 1 && (
                <span
                  aria-hidden="true"
                  className={
                    "absolute start-[0.9375rem] top-9 hidden h-[calc(100%-2.5rem)] w-px lg:block " +
                    (i < at ? "bg-primary" : "bg-border")
                  }
                />
              )}
              <span
                aria-hidden="true"
                className={
                  "inline-flex size-8 shrink-0 items-center justify-center rounded-full border text-sm font-semibold " +
                  (state === "current"
                    ? "border-primary bg-primary text-white"
                    : state === "done"
                      ? "border-primary bg-soft text-primary"
                      : "border-border bg-card text-muted")
                }
              >
                {state === "done" && !skipped ? (
                  <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.2">
                    <path d="M3.5 8.5l3 3 6-7" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                ) : skipped ? (
                  "–"
                ) : (
                  i + 1
                )}
              </span>
              <span
                aria-current={state === "current" ? "step" : undefined}
                className={
                  "pt-1 leading-tight " +
                  (state === "current" ? "font-semibold text-primary" : state === "done" ? "text-text" : "text-muted")
                }
              >
                {t(`steps.${id}`)}
                <span className="block text-sm font-normal text-muted">
                  {skipped ? t("steps.skipped") : state === "done" ? t("steps.done") : state === "current" ? t("steps.now") : ""}
                </span>
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
