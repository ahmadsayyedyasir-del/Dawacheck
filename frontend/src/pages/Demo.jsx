import { useEffect, useMemo, useState } from "react";
import data from "../demo/samples.json";
import ScanReveal, { SCAN_STEPS, prefersReducedMotion } from "../components/ScanReveal.jsx";
import { INK, ToneMark, toneOf } from "../components/StatusBadge.jsx";
import { btnPrimary, h1 } from "../components/ui.js";
import { useLang } from "../i18n/lang.jsx";

// Demo mode: three bundled sample checks (RED, AMBER, GREY), shaped exactly like GET /api/checks/{id}.
// They were made by running DawaCheck's own Python rules on fake prescriptions. No network is used.
export const SAMPLES = data.samples;

export function sampleResult(sample) {
  return {
    mode: "compare",
    check: sample.check,
    cached: false,
    imageIssue: "none",
    retakeAdvice: null,
    packImages: sample.packImages,
    demo: { key: sample.key },
  };
}

export default function Demo({ onRun }) {
  const { t } = useLang();
  return (
    <div>
      <h1 className={h1}>{t("demo.title")}</h1>
      <p className="mt-3 max-w-[62ch] text-lg text-muted">{t("demo.intro")}</p>
      <p className="mt-1 text-sm text-muted">{t("demo.how")}</p>

      <ul className="mt-8 grid gap-5 md:grid-cols-3">
        {SAMPLES.map((s) => {
          const tone = toneOf(s.check.overall);
          return (
            <li key={s.key} className="flex flex-col overflow-hidden rounded-lg border border-border bg-card shadow-card" data-sample={s.key}>
              <img src={s.packImages[0]} alt="" className="aspect-[3/2] w-full border-b border-border bg-bg object-cover" />
              <div className="flex flex-1 flex-col p-5">
                <p className={`flex items-center gap-2 text-sm font-semibold ${INK[tone]}`}>
                  <ToneMark tone={tone} />
                  {t(`tone.${tone}`)}
                  <span className="ms-auto rounded-md border border-border px-2 py-0.5 font-normal text-muted">{t("sample")}</span>
                </p>
                <h2 className="mt-2 text-xl font-semibold leading-snug">{t(`demo.${s.key}`)}</h2>
                <p className="mt-1 text-sm text-muted">
                  {t("demo.packs", { n: s.check.packs.length, l: s.check.lines.length })}
                </p>
                <button type="button" onClick={() => onRun(s)} className={`${btnPrimary} mt-5 self-start`}>
                  {t("demo.run")}
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// Plays the scan reveal on a sample. The ticks are paced by a timer, not a request, and the panel says
// "Sample data" the whole time.
export function DemoRun({ sample, onResults }) {
  const [done, setDone] = useState([]);
  const step = prefersReducedMotion() ? 0 : 650;

  useEffect(() => {
    const ids = SCAN_STEPS.map((id, i) => setTimeout(() => setDone((d) => [...d, id]), step * (i + 1)));
    return () => ids.forEach(clearTimeout);
  }, [sample, step]);

  const result = useMemo(() => sampleResult(sample), [sample]);
  const outcome = done.length === SCAN_STEPS.length ? result : null;
  return <ScanReveal done={done} outcome={outcome} photos={sample.packImages} sample onFinished={() => onResults(result)} />;
}
