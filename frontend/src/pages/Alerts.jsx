
import { useEffect, useState } from "react";
import { getAlerts } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import AlertForm from "../components/AlertForm.jsx";

export default function Alerts() {
  const [alerts, setAlerts] = useState(null);
  const [error, setError] = useState(null);

  // Function to load alerts from the backend
  function loadAlerts() {
    getAlerts().then((res) => {
      if (res.error) {
        setError(res);
      } else {
        setError(null);
        setAlerts(res.alerts);
      }
    });
  }

  // Load alerts when the page first opens
  useEffect(() => {
    loadAlerts();
  }, []);

  return (
    <div>
      <h1 className="font-print text-3xl font-bold">
        DRAP alerts we check against
      </h1>

      <p className="mt-2 max-w-prose text-ink-soft">
        Batch numbers from Drug Regulatory Authority of Pakistan alerts.
        Open the DRAP page to read the full alert.
      </p>

      <div className="mt-6">
        <AlertForm onAdded={loadAlerts} />
      </div>

      <div className="mt-6">
        <ErrorBanner error={error} />

        {!alerts && !error && (
          <p className="text-ink-soft">Loading alerts…</p>
        )}

        {alerts && alerts.length === 0 && (
          <p className="text-ink-soft">
            No alerts are saved yet.
          </p>
        )}

        {alerts && alerts.length > 0 && (
          <ul className="divide-y divide-rule rounded-lg border border-rule bg-sheet">
            {alerts.map((a) => (
              <li key={a.id} className="px-4 py-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="font-print text-xl font-bold">
                    {a.product_name}
                  </h2>

                  <span className="text-sm text-ink-soft">
                    Alert {a.alert_no}
                    {a.alert_date ? `, ${a.alert_date}` : ""}
                  </span>
                </div>

                <p className="mt-1 text-sm">
                  <span className="font-semibold capitalize text-red">
                    {a.classification}
                  </span>
                  {a.generic_name ? ` (${a.generic_name})` : ""}. {a.reason}
                </p>

                <p className="mt-2 text-sm">
                  Batches:{" "}
                  {a.batch_nos.map((b) => (
                    <span
                      key={b}
                      className="foil mr-1.5 inline-block rounded-sm px-2 py-0.5 font-semibold"
                    >
                      {b}
                    </span>
                  ))}
                </p>

                <a
                  href={a.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2 inline-block text-sm font-semibold underline"
                >
                  Open the DRAP page
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
