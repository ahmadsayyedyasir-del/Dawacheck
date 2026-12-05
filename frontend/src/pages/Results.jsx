import { useEffect, useMemo, useRef, useState } from "react";
import ResultCard, { NOT_SAFE_SENTENCE, RxLineCard } from "../components/ResultCard.jsx";
import { BAR, INK, TONE, ToneMark, statusKey, toneOf, worstTone } from "../components/StatusBadge.jsx";
import Disclaimer, { DISCLAIMER_EN, DISCLAIMER_UR } from "../components/Disclaimer.jsx";
import AudioButton from "../components/AudioButton.jsx";
import Notice from "../components/Notice.jsx";
import CachedBadge from "../components/CachedBadge.jsx";
import CompareTable from "../components/CompareTable.jsx";
import { itemStatuses, resultItems, withStrength } from "../components/slip.js";
import { btnQuiet, btnSecondary, card, h1, h2 } from "../components/ui.js";
import { En, useLang } from "../i18n/lang.jsx";

const OVERALLS = ["RED", "AMBER", "GREY"];

// Pack photos for the thumbnails: blob URLs of the files the user picked, or sample images in Demo mode.
function usePhotos(result) {
  const [urls, setUrls] = useState(result.packImages || []);
  useEffect(() => {
    if (result.packImages || !result.packFiles?.length) return undefined;
    const made = result.packFiles.map((f) => URL.createObjectURL(f));
    setUrls(made);
    return () => made.forEach((u) => URL.revokeObjectURL(u));
  }, [result]);
  return urls;
}

// result.mode "compare": { check, cached, imageIssue, retakeAdvice, packFiles | packImages, demo }.
// result.mode "packs": the POST /packs response (+ packFiles): no overall verdict, because only compare decides it.
// result.demo: { key, audio } in Demo mode (sample data, no network).
export default function Results({ result, onStartOver, demoNav }) {
  const { t } = useLang();
  const isCompare = result.mode === "compare";
  const imageIssue = isCompare ? result.imageIssue : result.image_issue;
  const retakeAdvice = isCompare ? result.retakeAdvice : result.retake_advice;
  const photos = usePhotos(result);
  const items = useMemo(() => resultItems(result), [result]);
  const title = useRef(null);

  useEffect(() => {
    title.current?.focus();
  }, []);

  const compare = isCompare ? result.check.compare : null;
  const overall = isCompare ? (OVERALLS.includes(compare.overall) ? compare.overall : "AMBER") : null;
  const lineById = isCompare ? Object.fromEntries(result.check.lines.map((l) => [l.id, l])) : {};
  const packById = Object.fromEntries((isCompare ? result.check.packs : result.packs).map((p) => [p.id, p]));

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <h1 ref={title} tabIndex={-1} className={`${h1} focus:outline-none`}>
          {isCompare ? t("results.titleCompare") : t("results.titlePacks")}
        </h1>
        {result.cached && <CachedBadge />}
        {result.demo && (
          <span className="rounded-md border border-primary px-2 py-0.5 text-sm font-semibold text-primary">{t("sample")}</span>
        )}
      </div>

      <Verdict overall={overall} items={items} result={result} />
      <Counters items={items} />

      {imageIssue && imageIssue !== "none" && (
        <Notice tone="amber" title={t("packs.photoHard")}>
          {retakeAdvice}
        </Notice>
      )}

      {!isCompare && (
        <p className="mt-6 text-muted">
          {items.length === 1 ? t("packs.found1") : t("packs.found", { n: items.length })}
        </p>
      )}

      {items.length > 0 ? (
        <section className="mt-8" aria-labelledby="table-title">
          <h2 id="table-title" className={`${h2} mb-3`}>
            {t("table.title")}
          </h2>
          <CompareTable items={items} photos={photos} packsOnly={!isCompare} />
        </section>
      ) : (
        <p className={`${card} mt-6 px-4 py-6`}>{t("packs.none")}</p>
      )}

      {isCompare && (
        <section className={`${card} print-break-avoid mt-8 p-5 sm:p-6`} aria-labelledby="schedule-title">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="schedule-title" className={h2}>
                {t("schedule.title")}
              </h2>
              <p className="text-sm text-muted">{t("schedule.help")}</p>
            </div>
            <AudioButton
              checkId={result.check.check_id}
              src={result.demo ? `/demo/audio/${result.demo.key}.wav` : undefined}
              className="no-print"
            />
          </div>
          <p lang="ur" dir="rtl" className="urdu mt-4 whitespace-pre-line text-xl leading-[2.4] sm:text-2xl">
            {compare.urdu_summary}
          </p>
          <En as="p" className="mt-4 whitespace-pre-line border-t border-dashed border-border pt-3 text-muted">
            {compare.english_summary}
          </En>
        </section>
      )}

      {items.length > 0 && (
        <section className="mt-10" aria-labelledby="details-title">
          <h2 id="details-title" className={`${h2} mb-3`}>
            {t("details.title")}
          </h2>
          <div className="grid gap-5 xl:grid-cols-2">
            {isCompare
              ? compare.results.map((r) => {
                  const pack = packById[r.pack_id];
                  return (
                    <RxLineCard
                      key={r.line_id}
                      line={lineById[r.line_id]}
                      result={r}
                      pack={pack}
                      photo={pack ? photos[pack.image_index] : undefined}
                    />
                  );
                })
              : result.packs.map((p) => <ResultCard key={p.id} pack={p} photo={photos[p.image_index]} />)}
          </div>

          {isCompare && compare.extra_packs.length > 0 && (
            <>
              <h3 className="mb-3 mt-8 text-lg font-semibold">{t("extra.title")}</h3>
              <div className="grid gap-5 xl:grid-cols-2">
                {compare.extra_packs.map((x) =>
                  packById[x.pack_id] ? (
                    <ResultCard
                      key={x.pack_id}
                      pack={packById[x.pack_id]}
                      status={x.status}
                      reason={x.reason}
                      photo={photos[packById[x.pack_id].image_index]}
                    />
                  ) : null,
                )}
              </div>
            </>
          )}
        </section>
      )}

      <div className="no-print mt-10 flex flex-wrap gap-3">
        {demoNav}
        <button type="button" onClick={onStartOver} className={btnSecondary}>
          {t("results.again")}
        </button>
      </div>

      <Disclaimer />
    </div>
  );
}

// The top banner: one sentence, coloured by the overall status (compare only), with Listen, Print, Copy.
function Verdict({ overall, items, result }) {
  const { t, lang } = useLang();
  const [copyState, setCopyState] = useState("");
  const tone = overall ? toneOf(overall) : null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(summaryText(result, items, overall, t, lang));
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  return (
    <section
      role="status"
      aria-label={overall ? t(`status.${overall}`) : t("overall.packs")}
      className={
        "print-break-avoid mt-5 rounded-lg border border-s-[6px] px-5 py-5 sm:px-6 " +
        (tone ? `${TONE[tone]} ${BAR[tone]}` : "border-border border-s-primary bg-card")
      }
    >
      <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-4">
        <div className="max-w-3xl">
          {tone && (
            <p className={`flex items-center gap-2 font-semibold ${INK[tone]}`}>
              <ToneMark tone={tone} />
              {t(`tone.${tone}`)}: {t(`status.${overall}`)}
            </p>
          )}
          <p className="mt-1 text-2xl font-semibold leading-snug text-text sm:text-3xl">
            {overall ? t(`overall.${overall}`) : t("overall.packs")}
          </p>
        </div>
        <div className="no-print flex flex-wrap items-center gap-2">
          {result.mode === "compare" && (
            <AudioButton checkId={result.check.check_id} src={result.demo ? `/demo/audio/${result.demo.key}.wav` : undefined} />
          )}
          <button type="button" onClick={() => window.print()} className={btnQuiet}>
            {t("print")}
          </button>
          <button type="button" onClick={copy} className={btnQuiet}>
            {t("copy")}
          </button>
        </div>
      </div>
      {copyState && (
        <p className="no-print mt-2 text-sm text-muted" role="status">
          {copyState === "copied" ? t("copied") : t("copyFailed")}
        </p>
      )}
    </section>
  );
}

// RED / AMBER / GREY counts over the table rows. Words and shapes as well as colour.
function Counters({ items }) {
  const { t } = useLang();
  if (!items.length) return null;
  const count = { red: 0, amber: 0, grey: 0 };
  items.forEach((it) => (count[worstTone(itemStatuses(it))] += 1));
  return (
    <ul aria-label={t("count.label")} className="mt-4 grid grid-cols-3 gap-3">
      {["red", "amber", "grey"].map((tone) => (
        <li
          key={tone}
          data-testid={`count-${tone}`}
          className={`rounded-lg border px-4 py-3 ${count[tone] ? TONE[tone] : "border-border bg-card text-muted"}`}
        >
          <span className="flex items-baseline gap-2">
            <span className="text-3xl font-semibold tabular-nums sm:text-4xl">{count[tone]}</span>
            <span className="flex items-center gap-1.5 font-semibold">
              <ToneMark tone={tone} />
              {t(`tone.${tone}`)}
            </span>
          </span>
          <span className="block text-sm">{t(`count.${tone}`)}</span>
        </li>
      ))}
    </ul>
  );
}

// Plain-text summary for the clipboard, in the page language. Always ends with both disclaimers.
function summaryText(result, items, overall, t, lang) {
  const out = ["DawaCheck"];
  if (result.demo) out.push(t("sample"));
  if (result.mode === "compare") {
    out.push(t(`overall.${overall}`), "");
    out.push(lang === "ur" ? result.check.compare.urdu_summary : result.check.compare.english_summary, "");
  } else {
    out.push(t("overall.packs"), "");
  }
  items.forEach((it) => {
    const p = it.pack;
    const name = it.line ? withStrength(it.line.drug_text, it.line.strength) : withStrength(p?.brand_name || p?.generic_name, p?.strength);
    const statuses = itemStatuses(it).filter(Boolean).map((s, i) => t(i === 0 ? statusKey(s, p) : `status.${s}`));
    const batch = p ? `${t("card.batch")} ${p.batch_no || "—"}, ${t("card.expiry")} ${p.exp_raw || "—"}` : t("table.addPhoto");
    out.push(`- ${name || t("card.noName")}: ${statuses.join("; ")}. ${batch}.`);
    if (p?.alert && p.alert_status === "ALERT_MATCH") out.push(`  ${t("slip.alert")} ${p.alert.alert_no}: ${p.alert.source_url}`);
    if (p?.alert_status === "NO_ALERT_FOUND") out.push(`  ${NOT_SAFE_SENTENCE}`);
  });
  out.push("", t("ask"), DISCLAIMER_EN, DISCLAIMER_UR);
  return out.join("\n");
}
