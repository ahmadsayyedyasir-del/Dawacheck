import { useEffect, useState } from "react";
import { deleteAlert, getAlerts } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import AlertForm from "../components/AlertForm.jsx";
import DrapReview from "../components/DrapReview.jsx";
import ImportAlerts from "../components/ImportAlerts.jsx";
import { card, h1, h2, link } from "../components/ui.js";

const SOURCE = { seed: "built in", import: "imported", manual: "added here", drap_review: "found on DRAP, approved here" };

export default function Alerts() {
  const [data, setData] = useState(null); // { alerts, count, last_verified }
  const [error, setError] = useState(null);

  function loadAlerts() {
    getAlerts().then((res) => {
      if (res.error) {
        setError(res);
      } else {
        setError(null);
        setData(res);
      }
    });
  }

  useEffect(() => {
    loadAlerts();
  }, []);

  async function remove(a) {
    if (!window.confirm(`Delete alert ${a.alert_no} (${a.product_name})?`)) return;
    const res = await deleteAlert(a.id);
    if (res.error) return setError(res);
    loadAlerts();
  }

  const alerts = data?.alerts;

  return (
    <div>
      <h1 className={h1}>DRAP alerts we check against</h1>
      <p className="mt-3 max-w-[70ch] text-lg text-muted">
        Batch numbers from Drug Regulatory Authority of Pakistan alerts, each checked by a person against its DRAP page.
        New alerts are found on dra.gov.pk automatically but are only used after someone approves them. A batch that
        is not in this list shows "No DRAP alert found", which does not mean the medicine is safe.
      </p>
      {data && (
        <p className="mt-3 text-sm font-semibold">
          {data.count} {data.count === 1 ? "alert" : "alerts"} saved
          {data.last_verified ? ` · last checked against DRAP on ${data.last_verified}` : ""}
        </p>
      )}

      {/* Desktop: review and saved alerts on the left, the manual forms beside them. One column on phones. */}
      <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] xl:items-start">
        <div className="min-w-0 space-y-6">
          <DrapReview onApproved={loadAlerts} />

          <div className="pt-4">
            <h2 className={`${h2} mb-3`}>Saved alerts</h2>
            <ErrorBanner error={error} onDismiss={() => setError(null)} />

            {!alerts && !error && <p className="text-muted">Loading alerts…</p>}
            {alerts && alerts.length === 0 && <p className="text-muted">No alerts are saved yet.</p>}

            {alerts && alerts.length > 0 && (
              <ul className="space-y-3">
                {[...alerts].reverse().map((a) => (
                  <li key={a.id} className={`${card} px-4 py-4 sm:px-5`}>
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-lg font-semibold">{a.product_name}</h3>
                      <span className="text-sm text-muted">
                        Alert <span className="font-mono">{a.alert_no}</span>
                        {a.alert_date ? `, ${a.alert_date}` : ""}
                      </span>
                    </div>

                    <p className="mt-1 text-sm">
                      <span className="font-semibold capitalize text-red">{a.classification}</span>
                      {a.generic_name ? ` (${a.generic_name})` : ""}. {a.reason}
                    </p>
                    {a.manufacturer && <p className="mt-1 text-sm text-muted">{a.manufacturer}</p>}

                    <p className="mt-3 flex flex-wrap items-center gap-1.5 text-sm">
                      <span className="text-muted">Batches:</span>
                      {a.batch_nos.map((b) => (
                        <span key={b} className="rounded-md border border-border bg-bg px-2 py-0.5 font-mono font-semibold">
                          {b}
                        </span>
                      ))}
                    </p>

                    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                      <a href={a.source_url} target="_blank" rel="noreferrer" className={link}>
                        Open the DRAP page
                      </a>
                      <span className="text-muted">
                        {SOURCE[a.source] || a.source}
                        {a.verified_on ? ` · checked ${a.verified_on}` : " · not checked yet"}
                      </span>
                      {a.source !== "seed" && (
                        <button type="button" onClick={() => remove(a)} className="font-medium text-red underline">
                          Delete
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="min-w-0 space-y-6 xl:sticky xl:top-8">
          <AlertForm onAdded={loadAlerts} />
          <ImportAlerts onImported={loadAlerts} />
        </div>
      </div>
    </div>
  );
}
