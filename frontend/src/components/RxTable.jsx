// Editable prescription lines. A line Gemini was unsure about is amber (confidence < 0.7 or legibility ≠ clear).
// One block per line (not a wide table), so it stays usable on a phone.
const COLUMNS = [
  ["drug_text", "Medicine"],
  ["strength", "Strength"],
  ["frequency_raw", "How often"],
  ["duration_raw", "How long"],
  ["notes", "Instructions (e.g. after meals)"],
];

export const isUnsure = (line) => line.confidence < 0.7 || line.legibility !== "clear";

export default function RxTable({ lines, original, onChange, disabled }) {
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
          <li key={ln.id} className="rounded-lg border border-rule bg-sheet p-4">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <span className="font-print text-lg font-bold">Line {ln.line_no}</span>
              {unsure && (
                <span className="rounded bg-amber-wash px-2 py-0.5 text-xs font-semibold text-amber ring-1 ring-inset ring-amber/40">
                  Hard to read: please check
                </span>
              )}
              {edited && <span className="rounded bg-grey-wash px-2 py-0.5 text-xs font-semibold text-grey">edited</span>}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {COLUMNS.map(([field, label]) => (
                <label key={field} className="block text-sm">
                  <span className="text-ink-soft">{label}</span>
                  <input
                    type="text"
                    value={ln[field] || ""}
                    onChange={(e) => edit(i, field, e.target.value)}
                    disabled={disabled}
                    required={field === "drug_text"}
                    dir="auto"
                    className={
                      "mt-1 block w-full rounded-md border px-3 py-2 text-base text-ink " +
                      (unsure ? "border-amber bg-amber-wash" : "border-rule bg-sheet")
                    }
                  />
                </label>
              ))}
            </div>
            <p className="mt-2 text-xs text-ink-soft">
              Copy what the doctor wrote. Leave a box empty if it is not written: we never fill it in for you.
            </p>
          </li>
        );
      })}
    </ol>
  );
}
