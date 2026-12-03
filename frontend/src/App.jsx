import { useState } from "react";
import NewCheck from "./pages/NewCheck.jsx";
import Results from "./pages/Results.jsx";
import ConfirmRx from "./pages/ConfirmRx.jsx";
import Alerts from "./pages/Alerts.jsx";

// Page switching with useState: no router library (SPEC decision 12).
export default function App() {
  const [page, setPage] = useState("new");
  const [result, setResult] = useState(null); // what Results shows
  const [draft, setDraft] = useState(null); // prescription lines waiting for "Looks right"

  function showResults(next) {
    setResult(next);
    setPage("results");
  }

  function showConfirm(next) {
    setDraft(next);
    setPage("confirm");
  }

  function startOver() {
    setResult(null);
    setDraft(null);
    setPage("new");
  }

  const navItem = (id, label, onClick) => (
    <button
      type="button"
      onClick={onClick}
      aria-current={page === id ? "page" : undefined}
      className={
        "rounded px-3 py-2 text-sm " +
        (page === id ? "bg-ink text-sheet" : "text-ink-soft hover:text-ink")
      }
    >
      {label}
    </button>
  );

  return (
    <div className="mx-auto min-h-screen max-w-2xl px-4 pb-16">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-rule py-4">
        <button type="button" onClick={startOver} className="text-left">
          <span className="font-print text-2xl font-bold tracking-tight">DawaCheck</span>
          <span className="block text-xs text-ink-soft">Before you take it, DawaCheck it.</span>
        </button>
        <nav className="flex gap-1" aria-label="Main">
          {navItem("new", "Check medicines", startOver)}
          {navItem("alerts", "DRAP alerts", () => setPage("alerts"))}
        </nav>
      </header>

      <main className="pt-6">
        {page === "new" && <NewCheck onResults={showResults} onDraft={showConfirm} />}
        {page === "confirm" && draft && <ConfirmRx draft={draft} onResults={showResults} onStartOver={startOver} />}
        {page === "results" && result && <Results result={result} onStartOver={startOver} />}
        {page === "alerts" && <Alerts />}
      </main>
    </div>
  );
}
