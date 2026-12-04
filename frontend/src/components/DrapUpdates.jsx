import { useState } from "react";
import { getDrapUpdates } from "../api.js";
import ErrorBanner from "./ErrorBanner.jsx";

// Asks the backend to read DRAP's official recall RSS feed and lists notices that are not saved here yet.
// The feed has no batch numbers, so a person opens each notice and saves its batches with the form below.
export default function DrapUpdates() {
  const [state, setState] = useState({ busy: false, data: null, error: null });

  async function check() {
    setState({ busy: true, data: null, error: null });
    const res = await getDrapUpdates();
    setState(res.error ? { busy: false, data: null, error: res } : { busy: false, data: res, error: null });
  }

  const missing = state.data ? state.data.notices.filter((n) => !n.in_database) : [];

  return (
    <section className="rounded-lg border border-rule bg-sheet p-4" aria-label="New DRAP notices">
      <h2 className="font-print text-xl font-bold">Look for new DRAP notices</h2>
      <p className="mt-1 text-sm text-ink-soft">
        Reads DRAP's official product-recall feed and shows notices that are not saved here yet. It saves nothing:
        the feed has no batch numbers, so open each notice and add its batches with the form below.
      </p>
      <button
        type="button"
        onClick={check}
        disabled={state.busy}
        className="mt-3 rounded-md border-2 border-ink px-4 py-2 font-print font-bold disabled:opacity-60"
      >
        {state.busy ? "Checking dra.gov.pk…" : "Check DRAP now"}
      </button>

      <div className="mt-3">
        <ErrorBanner error={state.error} onDismiss={() => setState({ ...state, error: null })} />
        {state.data && (
          <>
            <p className="text-sm font-semibold" aria-live="polite">
              {missing.length === 0
                ? `All ${state.data.notices.length} recent DRAP notices are saved here.`
                : `${missing.length} of ${state.data.notices.length} recent DRAP notices are not saved here yet.`}
            </p>
            {missing.length > 0 && (
              <ul className="mt-2 space-y-2">
                {missing.map((n) => (
                  <li key={n.link} className="rounded-md border-l-4 border-amber bg-amber-wash px-3 py-2 text-sm">
                    <a href={n.link} target="_blank" rel="noreferrer" className="font-semibold underline">
                      {n.title}
                    </a>
                    {n.published && <span className="block text-xs text-ink-soft">{n.published}</span>}
                    {n.review_note && <span className="mt-1 block">Not saved yet: {n.review_note}</span>}
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-xs text-ink-soft">Checked {state.data.checked_at} from {state.data.feed_url}</p>
          </>
        )}
      </div>
    </section>
  );
}
