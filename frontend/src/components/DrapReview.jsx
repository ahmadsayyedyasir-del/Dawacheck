import { useEffect, useState } from "react";
import { getDiscoveries, runDrapDiscovery } from "../api.js";
import DiscoveryCard from "./DiscoveryCard.jsx";
import ErrorBanner from "./ErrorBanner.jsx";

// "Check DRAP now" and the review list. The backend reads dra.gov.pk (feed, Recall Alerts, All Updates, Safety
// Alerts, alert PDFs), extracts what is printed, and saves new notices as pending. A person approves each one;
// only approved batch numbers are used to check medicine packs.
const TABS = [
  ["open", "To review", "pending,deferred"],
  ["approved", "Approved", "approved"],
  ["already_saved", "Already saved", "already_saved"],
  ["rejected", "Rejected", "rejected"],
  ["info", "Safety information", "not_applicable"],
];

export default function DrapReview({ onApproved }) {
  const [tab, setTab] = useState("open");
  const [data, setData] = useState(null); // { discoveries, counts, last_run }
  const [error, setError] = useState(null);
  const [run, setRun] = useState({ busy: false, result: null });
  const [older, setOlder] = useState(false);

  async function load(which = tab) {
    const status = TABS.find((t) => t[0] === which)[2];
    const res = await getDiscoveries({ status });
    if (res.error) setError(res);
    else setData(res);
  }

  useEffect(() => {
    load(tab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  async function check() {
    setRun({ busy: true, result: null });
    setError(null);
    const res = await runDrapDiscovery({ pages: older ? 3 : 1 });
    if (res.error) {
      setRun({ busy: false, result: null });
      setError(res);
    } else {
      setRun({ busy: false, result: res.run });
    }
    setTab("open");
    load("open");
  }

  function changed(updated) {
    if (updated.review_status === "approved") onApproved?.();
    // Refresh the counts; keep the card where it is so the reviewer sees the result.
    getDiscoveries({ status: TABS.find((t) => t[0] === tab)[2] }).then((res) => {
      if (!res.error) setData((old) => ({ ...res, discoveries: old.discoveries }));
    });
  }

  const counts = data?.counts || {};
  const count = (statuses) => statuses.split(",").reduce((n, s) => n + (counts[s] || 0), 0);
  const last = run.result || data?.last_run;
  const s = last?.summary;

  return (
    <section className="rounded-lg border border-rule bg-sheet p-4" aria-label="DRAP alert review">
      <h2 className="font-print text-xl font-bold">New DRAP alerts to review</h2>
      <p className="mt-1 max-w-prose text-sm text-ink-soft">
        Reads DRAP's official pages and alert PDFs and lists alerts that are new or have changed. Batch numbers are
        read automatically but are <strong>not used</strong> until you compare them with DRAP and approve them.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="button" onClick={check} disabled={run.busy}
          className="rounded-md border-2 border-ink px-4 py-2 font-print font-bold disabled:opacity-60">
          {run.busy ? "Checking dra.gov.pk… (DRAP's site is slow: the first check takes 2–4 minutes)" : "Check DRAP now"}
        </button>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={older} onChange={(e) => setOlder(e.target.checked)} />
          Also read older alerts (2 more pages)
        </label>
      </div>

      <div className="mt-3">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {last && (
          <p className="text-sm" aria-live="polite">
            <span className="font-semibold">
              {run.result ? "Just checked" : "Last checked"} {last.started_at.replace("T", " ").slice(0, 16)} UTC
            </span>
            {s &&
              ` · ${s.new} new, ${s.changed} changed, ${s.unchanged} unchanged, ${s.already_saved} already saved` +
                (s.not_read_yet ? `, ${s.not_read_yet} older not read yet` : "") +
                ` · ${last.requests_made} requests to dra.gov.pk`}
            {last.status === "partial" && " · some DRAP pages could not be read (see below)"}
          </p>
        )}
        {last?.errors?.length > 0 && (
          <details className="mt-1 text-xs text-ink-soft">
            <summary>{last.errors.length} problem(s) reaching DRAP</summary>
            <ul className="list-disc pl-5">
              {last.errors.map((e, i) => (
                <li key={i}>
                  {e.source}: {e.error}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>

      <div role="tablist" className="mt-4 flex flex-wrap gap-1 border-b border-rule">
        {TABS.map(([key, label, statuses]) => (
          <button key={key} role="tab" type="button" aria-selected={tab === key} onClick={() => setTab(key)}
            className={"rounded-t-md px-3 py-1.5 text-sm font-semibold " +
              (tab === key ? "bg-ink text-sheet" : "text-ink-soft hover:bg-foil")}>
            {label} ({count(statuses)})
          </button>
        ))}
      </div>

      <div className="mt-3 space-y-4">
        {!data && !error && <p className="text-sm text-ink-soft">Loading…</p>}
        {data && data.discoveries.length === 0 && (
          <p className="text-sm text-ink-soft">
            {tab === "open" ? "Nothing waiting for review. Press \"Check DRAP now\" to look for new alerts." : "None."}
          </p>
        )}
        {data?.discoveries.map((item) => (
          <DiscoveryCard key={`${item.id}-${item.review_status}-${item.has_draft}`} item={item} onChanged={changed} />
        ))}
      </div>
    </section>
  );
}
