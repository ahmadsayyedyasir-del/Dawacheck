import { useState } from "react";
import { compareCheck, confirmPrescription, getCheck, uploadPacks } from "../api.js";
import RxTable, { isUnsure } from "../components/RxTable.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import Disclaimer from "../components/Disclaimer.jsx";

const EDITABLE = ["drug_text", "strength", "frequency_raw", "duration_raw", "notes"];

// The user checks Gemini's reading of the prescription before anything is compared (safety rule 4).
// "Looks right" → PUT prescription → POST packs (if any) → POST compare → GET check → Results.
export default function ConfirmRx({ draft, onResults, onStartOver }) {
  const { checkId, lines: original, cached: rxCached, packFiles } = draft;
  const [lines, setLines] = useState(original);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);

  const unsureCount = original.filter(isUnsure).length;
  const missingName = lines.some((ln) => !(ln.drug_text || "").trim());

  async function confirm() {
    setError(null);
    setBusy("Saving the prescription…");
    const body = lines.map((ln) => Object.fromEntries([["id", ln.id], ...EDITABLE.map((f) => [f, ln[f] || null])]));
    const put = await confirmPrescription(checkId, body);
    if (put.error) return fail(put);

    let packs = null;
    if (packFiles.length) {
      setBusy("Reading the packs…");
      packs = await uploadPacks(checkId, packFiles);
      if (packs.error) return fail(packs);
    }

    setBusy("Comparing…");
    const compared = await compareCheck(checkId);
    if (compared.error) return fail(compared);
    const check = await getCheck(checkId);
    if (check.error) return fail(check);
    setBusy("");
    onResults({
      mode: "compare",
      check,
      cached: Boolean(rxCached || packs?.cached),
      imageIssue: packs?.image_issue || "none",
      retakeAdvice: packs?.retake_advice || null,
    });
  }

  function fail(res) {
    setBusy("");
    setError(res);
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-print text-3xl font-bold">Check the prescription</h1>
        {rxCached && (
          <span className="rounded bg-grey-wash px-2 py-0.5 text-xs font-semibold text-grey" title="Saved answer, replayed without calling Gemini">
            cached
          </span>
        )}
      </div>
      <p className="mt-1 max-w-prose text-ink-soft">
        This is what we read. Compare it with the paper and fix anything that is wrong.
        {unsureCount > 0 && ` ${unsureCount} ${unsureCount === 1 ? "line was" : "lines were"} hard to read (amber).`}
      </p>

      <div className="mt-6">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {lines.length === 0 ? (
          <p className="rounded-md bg-sheet px-4 py-6 ring-1 ring-rule">
            No medicine lines were found. Take a closer photo of the prescription.
          </p>
        ) : (
          <RxTable lines={lines} original={original} onChange={setLines} disabled={Boolean(busy)} />
        )}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={confirm}
            disabled={Boolean(busy) || lines.length === 0 || missingName}
            className="w-full rounded-md bg-ink px-5 py-3.5 font-print text-lg font-bold text-sheet disabled:cursor-not-allowed disabled:opacity-40 sm:w-auto"
          >
            {busy || "Looks right"}
          </button>
          <button type="button" onClick={onStartOver} disabled={Boolean(busy)} className="px-2 py-3 text-sm underline">
            Start again
          </button>
        </div>
        {missingName && <p className="mt-2 text-sm font-semibold text-amber">Every line needs a medicine name.</p>}
        {!busy && packFiles.length === 0 && lines.length > 0 && (
          <p className="mt-2 text-sm text-ink-soft">No pack photos were added, so every line will show as not found.</p>
        )}
      </div>

      <Disclaimer />
    </div>
  );
}
