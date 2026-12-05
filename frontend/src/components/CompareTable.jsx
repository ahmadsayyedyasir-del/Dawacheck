import StatusBadge, { BAR, worstTone } from "./StatusBadge.jsx";
import { DRAP_ALERTS_URL, NotSafe, PackThumb } from "./ResultCard.jsx";
import { itemStatuses, stampFor, whyFor, withoutNotSafe, withStrength } from "./slip.js";
import { En, Mono, useLang } from "../i18n/lang.jsx";
import { link } from "./ui.js";

// "Prescription vs pack": one row per prescription line (and per extra pack). A real table on desktop;
// on phones each row becomes a block with its own labels. Every status and reason comes from Python.
// photos[image_index] is the pack photo (a blob URL, or a sample image in Demo mode).
export default function CompareTable({ items, photos = [], packsOnly = false }) {
  const { t, lang } = useLang();
  const th = "px-4 py-3 text-start text-sm font-semibold text-muted";
  const td = "block px-4 py-1.5 align-top lg:table-cell lg:py-4";
  const cellLabel = (k) => <span className="mb-0.5 block text-sm text-muted lg:hidden">{t(k)}</span>;

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card shadow-card">
      <table className="block w-full border-collapse lg:table">
        <thead className="hidden lg:table-header-group">
          <tr className="border-b border-border bg-bg">
            {!packsOnly && <th className={th}>{t("table.prescribed")}</th>}
            <th className={th}>{t("table.pack")}</th>
            <th className={th}>{t("table.batchExp")}</th>
            <th className={`${th} w-[34%]`}>{t("table.status")}</th>
            <th className={th}>{t("table.drap")}</th>
          </tr>
        </thead>
        <tbody className="block lg:table-row-group">
          {items.map((item) => {
            const p = item.pack;
            const tone = worstTone(itemStatuses(item));
            const showsAlert = p?.alert && (p.alert_status === "ALERT_MATCH" || p.alert_status === "POSSIBLE_MATCH");
            const packName = p ? withStrength(p.brand_name || p.generic_name, p.strength) || t("card.noName") : null;
            // The one reason behind the row's colour; the cards below show every reason.
            const why = [withoutNotSafe(whyFor(stampFor(itemStatuses(item)), item))].filter(Boolean);
            return (
              <tr
                key={item.key}
                data-tone={tone}
                className={`print-break-avoid block border-b border-s-[6px] border-border py-3 last:border-b-0 lg:table-row lg:py-0 ${BAR[tone]}`}
              >
                {!packsOnly && (
                  <td className={td}>
                    {cellLabel("table.prescribed")}
                    {item.line ? (
                      <>
                        <span className="block text-lg font-semibold leading-snug">
                          {withStrength(item.line.drug_text || t("card.lineNoName", { n: item.line.line_no }), item.line.strength)}
                        </span>
                        <span className="block text-sm text-muted">
                          <En>{[item.line.frequency_raw, item.line.duration_raw].filter(Boolean).join(", ")}</En>
                        </span>
                      </>
                    ) : (
                      <span className="text-muted">{t("table.notOnRx")}</span>
                    )}
                  </td>
                )}
                <td className={td}>
                  {cellLabel("table.pack")}
                  {p ? (
                    <span className="flex items-start gap-3">
                      <PackThumb src={photos[p.image_index]} name={packName} className="w-20" />
                      <span>
                        <span className="block font-semibold leading-snug">{packName}</span>
                        {p.generic_name && p.brand_name && <span className="block text-sm text-muted">{p.generic_name}</span>}
                      </span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-2 rounded-md border border-dashed border-grey/50 bg-grey-wash px-2.5 py-1.5 text-sm font-semibold text-grey">
                      {t("table.addPhoto")}
                    </span>
                  )}
                </td>
                <td className={td}>
                  {cellLabel("table.batchExp")}
                  {p ? (
                    <span className="block whitespace-nowrap text-base font-semibold leading-relaxed">
                      <Mono className="block">{p.batch_no || "—"}</Mono>
                      <Mono className="block">{p.exp_raw || "—"}</Mono>
                    </span>
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </td>
                <td className={td}>
                  {cellLabel("table.status")}
                  <span className="flex flex-wrap gap-1.5">
                    {item.status && <StatusBadge status={item.status} pack={p} />}
                    {p && <StatusBadge status={p.alert_status} />}
                    {p && <StatusBadge status={p.expiry_status} />}
                  </span>
                  {why.length > 0 && (
                    <p className="mt-2 text-sm leading-relaxed">
                      <span className="font-semibold">{t("card.why")} </span>
                      <En className="text-muted">{why.join(" ")}</En>
                    </p>
                  )}
                  {p?.alert_status === "NO_ALERT_FOUND" && <NotSafe className="mt-1 text-sm font-semibold" />}
                </td>
                <td className={td}>
                  {cellLabel("table.drap")}
                  {showsAlert ? (
                    <a href={p.alert.source_url} target="_blank" rel="noreferrer" className={`${link} font-semibold`}>
                      {t("slip.alert")} <Mono>{p.alert.alert_no}</Mono>
                    </a>
                  ) : (
                    <a href={DRAP_ALERTS_URL} target="_blank" rel="noreferrer" className={`${link} text-sm`}>
                      {t("card.drapList")}
                    </a>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {lang === "ur" && <p className="border-t border-border px-4 py-2 text-sm text-muted">{t("table.englishNote")}</p>}
    </div>
  );
}
