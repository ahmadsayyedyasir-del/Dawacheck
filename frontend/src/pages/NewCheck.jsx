import { useEffect, useState } from "react";
import { createCheck, uploadPacks, uploadPrescription } from "../api.js";
import UploadZone from "../components/UploadZone.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import Disclaimer from "../components/Disclaimer.jsx";
import Notice from "../components/Notice.jsx";
import ScanReveal from "../components/ScanReveal.jsx";
import { btnPrimary, h1 } from "../components/ui.js";
import { useLang } from "../i18n/lang.jsx";

// With a prescription photo: read it first, then ConfirmRx (packs are sent after "Looks right").
// Without one: packs only, with the scan reveal while the packs are read, then pack results
// (no overall verdict, because only compare decides that).
export default function NewCheck({ onResults, onDraft }) {
  const { t } = useLang();
  const [rx, setRx] = useState([]);
  const [packs, setPacks] = useState([]);
  const [rxRetake, setRxRetake] = useState(null); // image_issue of the prescription photo
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [retake, setRetake] = useState(null); // pack response with image_issue != none
  const [scan, setScan] = useState(null); // { done, outcome, photos } while the packs-only check runs

  useEffect(() => () => scan?.photos.forEach((u) => URL.revokeObjectURL(u)), [scan?.photos]);

  async function check() {
    setBusy(true);
    setError(null);
    setRetake(null);
    setRxRetake(null);
    if (!rx.length) setScan({ done: [], outcome: null, photos: packs.map((f) => URL.createObjectURL(f)) });

    const created = await createCheck();
    if (created.error) return fail(created);
    if (rx.length) {
      const read = await uploadPrescription(created.check_id, rx[0]);
      setBusy(false);
      if (read.error) return setError(read);
      if (read.image_issue !== "none") return setRxRetake(read.image_issue);
      return onDraft({ checkId: created.check_id, lines: read.lines, cached: read.cached, packFiles: packs });
    }
    const res = await uploadPacks(created.check_id, packs);
    if (res.error) return fail(res);
    if (res.image_issue !== "none") {
      // A retake is not a result: no slip is printed.
      setScan(null);
      setBusy(false);
      return setRetake(res);
    }
    // POST /packs reads the batch and expiry and checks the DRAP alerts in one call (SPEC workflow 02).
    setScan((s) => ({ ...s, done: ["batch", "drap"], outcome: { mode: "packs", checkId: created.check_id, ...res } }));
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
        skipped={["rx", "urdu"]}
        outcome={scan.outcome}
        photos={scan.photos}
        onFinished={() => onResults({ ...scan.outcome, packFiles: packs })}
      />
    );
  }

  const ready = rx.length > 0 || packs.length > 0;
  const label = busy
    ? t("new.readingRx")
    : rx.length
      ? t("new.readRx")
      : packs.length === 1
        ? t("new.checkPack")
        : packs.length
          ? t("new.checkPacks", { n: packs.length })
          : t("new.checkNone");

  return (
    <div>
      <h1 className={h1}>{t("new.title")}</h1>
      <p className="mt-3 max-w-[62ch] text-lg text-muted">{t("new.intro")}</p>

      <div className="mt-8">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {retake && (
          <Notice tone="amber" className="mb-5" title={t("new.retakePacks")}>
            {retake.retake_advice && <p>{retake.retake_advice}</p>}
            <button
              type="button"
              onClick={() => onResults({ mode: "packs", ...retake, packFiles: packs })}
              className="mt-1 py-1 font-semibold text-link underline"
            >
              {t("new.seeWhatRead")}
            </button>
          </Notice>
        )}

        {rxRetake && (
          <Notice
            tone="amber"
            className="mb-5"
            title={t("new.retakeRx", { issue: t(`issue.${rxRetake}`) === `issue.${rxRetake}` ? t("issue.other") : t(`issue.${rxRetake}`) })}
          >
            {t("new.retakeRxHelp")}
          </Notice>
        )}

        <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <UploadZone
            label={t("new.rx")}
            badge={t("new.optional")}
            hint={t("new.rxHint")}
            max={1}
            files={rx}
            onChange={setRx}
            disabled={busy}
          />
          <UploadZone label={t("new.packs")} hint={t("new.packsHint")} max={4} files={packs} onChange={setPacks} disabled={busy}>
            <div className="mt-4 rounded-lg bg-soft/60 px-4 py-3">
              <p className="font-semibold">{t("new.tip")}</p>
              <p className="text-sm">{t("new.tipGlare")}</p>
            </div>
          </UploadZone>
        </div>

        <div className="mt-8 flex flex-wrap items-center gap-4">
          <button type="button" onClick={check} disabled={busy || !ready} className={`${btnPrimary} w-full px-8 text-lg sm:w-auto`}>
            {label}
          </button>
          {busy && (
            <p className="text-muted" aria-live="polite">
              {t("new.takesMinute")}
            </p>
          )}
        </div>
      </div>

      <Disclaimer />
    </div>
  );
}
