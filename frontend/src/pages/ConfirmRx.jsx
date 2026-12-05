import { useEffect, useState } from "react";
import { compareCheck, confirmPrescription, getCheck, uploadPacks } from "../api.js";
import RxTable, { isUnsure } from "../components/RxTable.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import Disclaimer from "../components/Disclaimer.jsx";
import CachedBadge from "../components/CachedBadge.jsx";
import ScanReveal from "../components/ScanReveal.jsx";
import { btnPrimary, h1 } from "../components/ui.js";
import { useLang } from "../i18n/lang.jsx";

const EDITABLE = ["drug_text", "strength", "frequency_raw", "duration_raw", "notes"];

// The user checks Gemini's reading of the prescription before anything is compared (safety rule 4).
// "Looks right" → PUT prescription → POST packs (if any) → POST compare → GET check → Results.
// The scan reveal runs during those calls; each tick appears only when its call has returned.
export default function ConfirmRx({ draft, onResults, onStartOver }) {
  const { t } = useLang();
  const { checkId, lines: original, cached: rxCached, packFiles } = draft;
  const [lines, setLines] = useState(original);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [scan, setScan] = useState(null); // { done, outcome, photos }

  useEffect(() => () => scan?.photos.forEach((u) => URL.revokeObjectURL(u)), [scan?.photos]);

  const unsureCount = original.filter(isUnsure).length;
  // An unreadable line may be confirmed with no name: the user is never pushed to guess it.
  const missingName = lines.some((ln) => ln.legibility !== "unreadable" && !(ln.drug_text || "").trim());
  const tick = (...ids) => setScan((s) => s && { ...s, done: [...s.done, ...ids] });

  async function confirm() {
    setError(null);
    setBusy(true);
    const body = lines.map((ln) => Object.fromEntries([["id", ln.id], ...EDITABLE.map((f) => [f, ln[f] || null])]));
    const put = await confirmPrescription(checkId, body);
    if (put.error) return fail(put);

    // The prescription was read on the previous step, and is now confirmed.
    setScan({ done: ["rx"], outcome: null, photos: packFiles.map((f) => URL.createObjectURL(f)) });

    let packs = null;
    if (packFiles.length) {
      packs = await uploadPacks(checkId, packFiles);
      if (packs.error) return fail(packs);
    }
    tick("batch", "drap");

    const compared = await compareCheck(checkId);
    if (compared.error) return fail(compared);
    const check = await getCheck(checkId);
    if (check.error) return fail(check);
    tick("urdu");
    setScan((s) => ({
      ...s,
      outcome: {
        mode: "compare",
        check,
        cached: Boolean(rxCached || packs?.cached),
        imageIssue: packs?.image_issue || "none",
        retakeAdvice: packs?.retake_advice || null,
        packFiles,
      },
    }));
  }

  function fail(res) {
    setBusy(false);
    setScan(null);
    setError(res);
  }

  if (scan) {
    return (
      <ScanReveal
        done={scan.done}
        outcome={scan.outcome}
        photos={scan.photos}
        skipped={packFiles.length ? [] : ["batch", "drap"]}
        onFinished={() => onResults(scan.outcome)}
      />
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className={h1}>{t("confirm.title")}</h1>
        {rxCached && <CachedBadge />}
      </div>
      <p className="mt-3 max-w-[62ch] text-lg text-muted">
        {t("confirm.intro")}
        {unsureCount > 0 && ` ${unsureCount === 1 ? t("confirm.unsure1") : t("confirm.unsure", { n: unsureCount })}`}
      </p>

      <div className="mt-8">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {lines.length === 0 ? (
          <p className="rounded-lg border border-border bg-card px-4 py-6">{t("confirm.noLines")}</p>
        ) : (
          <RxTable lines={lines} original={original} onChange={setLines} disabled={busy} />
        )}

        <div className="mt-8 flex flex-wrap items-center gap-4">
          <button
            type="button"
            onClick={confirm}
            disabled={busy || lines.length === 0 || missingName}
            className={`${btnPrimary} w-full px-8 text-lg sm:w-auto`}
          >
            {t("confirm.ok")}
          </button>
          <button
            type="button"
            onClick={onStartOver}
            disabled={busy}
            className="px-2 py-3 font-medium text-link underline disabled:opacity-50"
          >
            {t("confirm.again")}
          </button>
        </div>
        <p className="mt-2 text-sm text-muted">{t("confirm.rule")}</p>
        {missingName && <p className="mt-2 text-sm font-semibold text-amber-ink">{t("confirm.needName")}</p>}
        {!busy && packFiles.length === 0 && lines.length > 0 && <p className="mt-2 text-sm text-muted">{t("confirm.noPacks")}</p>}
      </div>

      <Disclaimer />
    </div>
  );
}
