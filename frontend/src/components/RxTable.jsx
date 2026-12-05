// Editable prescription lines. A line Gemini was unsure about is amber (confidence < 0.9 or legibility ≠ clear),
// the same rule the backend uses: such a line, confirmed unedited, is never counted as a match.
import { card } from "./ui.js";
import { useLang } from "../i18n/lang.jsx";

// One block per line (not a wide table), so it stays usable on a phone.
const COLUMNS = [
  ["drug_text", "rx.drug"],
  ["strength", "rx.strength"],
  ["frequency_raw", "rx.freq"],
  ["duration_raw", "rx.dur"],
  ["notes", "rx.notes"],
];

export const isUnsure = (line) => line.confidence < 0.9 || line.legibility !== "clear";

export default function RxTable({ lines, original, onChange, disabled }) {
  const { t } = useLang();
  function edit(i, field, value) {
    onChange(lines.map((ln, j) => (j === i ? { ...ln, [field]: value } : ln)));
  }

  return (
    <ol className="space-y-4">
      {lines.map((ln, i) => {
        const unsure = isUnsure(ln);
        const before = original[i];
        const edited = COLUMNS.some(([f]) => (ln[f] || "") !== (before[f] || ""));
        return (
          <li key={ln.id} className={`${card} border-s-[6px] p-4 sm:p-5 ${unsure ? "border-s-amber" : "border-s-border"}`}>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <span className="text-lg font-semibold">{t("rx.line", { n: ln.line_no })}</span>
              {unsure && (
                <span className="rounded-md border border-amber/50 bg-amber-wash px-2 py-0.5 text-sm font-semibold text-amber-ink">
                  {t("rx.hard")}
                </span>
              )}
              {edited && (
                <span className="rounded-md border border-border bg-bg px-2 py-0.5 text-sm font-semibold text-muted">
                  {t("rx.edited")}
                </span>
              )}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-[2fr_1fr_1fr_1fr]">
              {COLUMNS.map(([field, key]) => (
                <label key={field} className={`block text-sm ${field === "notes" ? "sm:col-span-2 xl:col-span-4" : ""}`}>
                  <span className="font-medium text-muted">{t(key)}</span>
                  <input
                    type="text"
                    value={ln[field] || ""}
                    onChange={(e) => edit(i, field, e.target.value)}
                    disabled={disabled}
                    required={field === "drug_text" && ln.legibility !== "unreadable"}
                    dir="auto"
                    className={
                      "mt-1 block w-full rounded-lg border px-3 py-2.5 text-lg text-text focus:border-link focus:outline-none focus:ring-2 focus:ring-link/30 " +
                      (field === "drug_text" ? "font-semibold " : "") +
                      (unsure ? "border-amber bg-amber-wash" : "border-border bg-white")
                    }
                  />
                </label>
              ))}
            </div>
            {ln.legibility === "unreadable" && <p className="mt-3 text-sm font-semibold text-amber-ink">{t("rx.unreadable")}</p>}
            <p className="mt-3 text-sm text-muted">{t("rx.help")}</p>
          </li>
        );
      })}
    </ol>
  );
}
