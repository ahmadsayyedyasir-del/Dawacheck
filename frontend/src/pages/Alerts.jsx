import { useEffect, useState } from "react";
import { deleteAlert, getAlerts } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import AlertForm from "../components/AlertForm.jsx";
import DrapReview from "../components/DrapReview.jsx";
import ImportAlerts from "../components/ImportAlerts.jsx";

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
      <h1 className="font-print text-3xl font-bold">DRAP alerts we check against</h1>
      <p className="mt-2 max-w-prose text-ink-soft">
        Batch numbers from Drug Regulatory Authority of Pakistan alerts, each checked by a person against its DRAP page.
        New alerts are found on dra.gov.pk automatically but are only used after someone approves them. A batch that
        is not in this list shows "No DRAP alert found", which does not mean the medicine is safe.
      </p>
      {data && (
        <p className="mt-2 text-sm font-semibold">
          {data.count} {data.count === 1 ? "alert" : "alerts"} saved
          {data.last_verified ? ` · last checked against DRAP on ${data.last_verified}` : ""}
        </p>
      )}

      <div className="mt-6 space-y-6">
        <DrapReview onApproved={loadAlerts} />
        <AlertForm onAdded={loadAlerts} />
        <ImportAlerts onImported={loadAlerts} />
      </div>

      <div className="mt-8">
        <h2 className="mb-3 font-print text-2xl font-bold">Saved alerts</h2>
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {!alerts && !error && <p className="text-ink-soft">Loading alerts…</p>}
        {alerts && alerts.length === 0 && <p className="text-ink-soft">No alerts are saved yet.</p>}

        {alerts && alerts.length > 0 && (
          <ul className="divide-y divide-rule rounded-lg border border-rule bg-sheet">
            {[...alerts].reverse().map((a) => (
              <li key={a.id} className="px-4 py-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-print text-xl font-bold">{a.product_name}</h3>
                  <span className="text-sm text-ink-soft">
                    Alert {a.alert_no}
                    {a.alert_date ? `, ${a.alert_date}` : ""}
                  </span>
                </div>

                <p className="mt-1 text-sm">
                  <span className="font-semibold capitalize text-red">{a.classification}</span>
                  {a.generic_name ? ` (${a.generic_name})` : ""}. {a.reason}
                </p>
                {a.manufacturer && <p className="mt-1 text-sm text-ink-soft">{a.manufacturer}</p>}

                <p className="mt-2 text-sm">
                  Batches:{" "}
                  {a.batch_nos.map((b) => (
                    <span key={b} className="foil mr-1.5 inline-block rounded-sm px-2 py-0.5 font-semibold">
                      {b}
                    </span>
                  ))}
                </p>

                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                  <a href={a.source_url} target="_blank" rel="noreferrer" className="font-semibold underline">
                    Open the DRAP page
                  </a>
                  <span className="text-ink-soft">
                    {SOURCE[a.source] || a.source}
                    {a.verified_on ? ` · checked ${a.verified_on}` : " · not checked yet"}
                  </span>
                  {a.source !== "seed" && (
                    <button type="button" onClick={() => remove(a)} className="text-red underline">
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
  );
}
