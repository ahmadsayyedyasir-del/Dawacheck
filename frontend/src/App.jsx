import { useState } from "react";
import NewCheck from "./pages/NewCheck.jsx";
import Results from "./pages/Results.jsx";
import ConfirmRx from "./pages/ConfirmRx.jsx";
import Alerts from "./pages/Alerts.jsx";
import Demo, { DemoRun, SAMPLES } from "./pages/Demo.jsx";
import Stepper from "./components/Stepper.jsx";
import ChatAssistant from "./components/ChatAssistant.jsx";
import { btnSecondary } from "./components/ui.js";
import { LangProvider, useLang } from "./i18n/lang.jsx";

// Page switching with useState: no router library (SPEC decision 12).
export default function App() {
  return (
    <LangProvider>
      <Shell />
    </LangProvider>
  );
}

function Shell() {
  const { t } = useLang();
  const [page, setPage] = useState("new"); // new | confirm | results | alerts | demo | demo-run
  const [result, setResult] = useState(null); // what Results shows
  const [draft, setDraft] = useState(null); // prescription lines waiting for "Looks right"
  const [sample, setSample] = useState(null); // Demo mode: the sample being played

  function showResults(next) {
    setResult(next);
    setPage("results");
    window.scrollTo?.(0, 0);
  }

  function showConfirm(next) {
    setDraft(next);
    setPage("confirm");
  }

  function startOver() {
    setResult(null);
    setDraft(null);
    setSample(null);
    setPage("new");
  }

  function runSample(s) {
    setSample(s);
    setPage("demo-run");
    window.scrollTo?.(0, 0);
  }

  const inDemo = page === "demo" || page === "demo-run" || (page === "results" && result?.demo);
  const checking = !inDemo && page !== "alerts";
  // No stepper in Demo mode: the samples skip the photo and confirm steps.
  const step = inDemo ? null : { new: "photos", confirm: "confirm", results: "result" }[page];
  const nextSample = sample && SAMPLES[(SAMPLES.indexOf(sample) + 1) % SAMPLES.length];
  // What the chat assistant talks about: the result on screen (Demo mode: the sample, offline).
  const shown = page === "results" ? result : null;
  const chatCheckId = shown && !shown.demo ? (shown.mode === "compare" ? shown.check.check_id : shown.checkId ?? null) : null;
  const chatColour = shown?.mode === "compare" ? shown.check.overall : null;

  const navItem = (active, label, onClick) => (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={
        "border-b-2 px-1 py-2 font-semibold " +
        (active ? "border-primary text-primary" : "border-transparent text-muted hover:text-text")
      }
    >
      {label}
    </button>
  );

  return (
    <div className="min-h-screen">
      <header className="no-print border-b border-border bg-card">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-x-8 gap-y-3 px-4 py-3 sm:px-8">
          <button type="button" onClick={startOver} className="text-start" aria-label={t("app.home")}>
            <span className="flex items-baseline gap-2" dir="ltr">
              <span className="text-2xl font-bold tracking-tight text-primary sm:text-[1.75rem]">DawaCheck</span>
              <span className="rounded border border-primary px-1.5 font-mono text-xs font-semibold text-primary">Rx</span>
            </span>
            <span className="block text-sm text-muted">{t("app.tagline")}</span>
          </button>

          <nav className="flex gap-6" aria-label={t("nav.label")}>
            {navItem(checking, t("nav.check"), startOver)}
            {navItem(page === "alerts", t("nav.alerts"), () => setPage("alerts"))}
          </nav>

          <div className="flex items-center gap-3">
            <LangToggle />
            <button
              type="button"
              onClick={() => setPage("demo")}
              aria-current={inDemo ? "page" : undefined}
              className={`${btnSecondary} py-2 ${inDemo ? "bg-soft" : ""}`}
            >
              {t("nav.demo")}
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-[1440px] px-4 pb-16 pt-6 sm:px-8 sm:pt-10">
        <div className={step ? "lg:grid lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-12 xl:grid-cols-[15rem_minmax(0,1fr)]" : ""}>
          {step && (
            <aside className="mb-6 lg:mb-0">
              <div className="lg:sticky lg:top-8">
                <Stepper current={step} skipConfirm={result?.mode === "packs"} />
              </div>
            </aside>
          )}

          <main className="min-w-0">
            {page === "new" && <NewCheck onResults={showResults} onDraft={showConfirm} />}
            {page === "confirm" && draft && <ConfirmRx draft={draft} onResults={showResults} onStartOver={startOver} />}
            {page === "results" && result && (
              <Results
                key={result.demo?.key || "check"}
                result={result}
                onStartOver={startOver}
                demoNav={
                  result.demo && (
                    <>
                      <button type="button" onClick={() => runSample(nextSample)} className={btnSecondary}>
                        {t("demo.next")}
                      </button>
                      <button type="button" onClick={() => setPage("demo")} className={btnSecondary}>
                        {t("demo.all")}
                      </button>
                    </>
                  )
                }
              />
            )}
            {page === "alerts" && <Alerts />}
            {page === "demo" && <Demo onRun={runSample} />}
            {page === "demo-run" && sample && <DemoRun key={sample.key} sample={sample} onResults={showResults} />}
          </main>
        </div>
      </div>
      <ChatAssistant checkId={chatCheckId} colour={chatColour} demo={inDemo} demoCheck={shown?.demo ? shown.check : null} />
    </div>
  );
}

// EN | اردو. Switches every UI label and the page direction.
function LangToggle() {
  const { lang, setLang, t } = useLang();
  const opt = (code, label, extra = "") => (
    <button
      type="button"
      onClick={() => setLang(code)}
      aria-pressed={lang === code}
      lang={code}
      className={
        "px-3 py-1.5 text-sm font-semibold " +
        extra +
        (lang === code ? " bg-primary text-white" : " bg-card text-primary hover:bg-soft")
      }
    >
      {label}
    </button>
  );
  return (
    <div role="group" aria-label={t("lang.label")} dir="ltr" className="inline-flex overflow-hidden rounded-lg border border-primary">
      {opt("en", "EN")}
      {opt("ur", "اردو", "font-urdu leading-none")}
    </div>
  );
}
