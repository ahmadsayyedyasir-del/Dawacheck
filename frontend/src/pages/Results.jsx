import ResultCard, { RxLineCard } from "../components/ResultCard.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import Disclaimer from "../components/Disclaimer.jsx";
import AudioButton from "../components/AudioButton.jsx";

// Overall sentences (SPEC 8.9). Never green, never "safe" (safety rule 1).
const OVERALL = {
  RED: ["border-red bg-red-wash text-red", "Problem found. Contact a pharmacist before using this medicine."],
  AMBER: ["border-amber bg-amber-wash text-amber", "Some things need checking. Ask your pharmacist."],
  GREY: ["border-grey bg-grey-wash text-grey", "No problems found in what we could read. Confirm with your pharmacist."],
};

// result.mode "compare": { check, cached, imageIssue, retakeAdvice }: grouped by prescription line.
// result.mode "packs": the POST /packs response: pack cards only, no overall banner.
export default function Results({ result, onStartOver }) {
  const isCompare = result.mode === "compare";
  const imageIssue = isCompare ? result.imageIssue : result.image_issue;
  const retakeAdvice = isCompare ? result.retakeAdvice : result.retake_advice;

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-print text-3xl font-bold">{isCompare ? "Your check" : "What we read"}</h1>
        {result.cached && (
          <span className="rounded bg-grey-wash px-2 py-0.5 text-xs font-semibold text-grey" title="Saved answer, replayed without calling Gemini">
            cached
          </span>
        )}
      </div>

      {imageIssue && imageIssue !== "none" && (
        <div role="alert" className="mt-5 rounded-md border-l-4 border-amber bg-amber-wash px-4 py-3">
          <p className="font-semibold text-amber">A pack photo was hard to read, so no batch was checked.</p>
          {retakeAdvice && <p className="mt-1 text-sm">{retakeAdvice}</p>}
        </div>
      )}

      {isCompare ? <CompareView check={result.check} /> : <PacksView packs={result.packs} />}

      <button
        type="button"
        onClick={onStartOver}
        className="mt-8 w-full rounded-md border-2 border-ink px-5 py-3 font-print text-lg font-bold sm:w-auto"
      >
        Check other medicines
      </button>

      <Disclaimer />
    </div>
  );
}

function CompareView({ check }) {
  const { compare, lines, packs } = check;
  const lineById = Object.fromEntries(lines.map((l) => [l.id, l]));
  const packById = Object.fromEntries(packs.map((p) => [p.id, p]));
  const [tone, sentence] = OVERALL[compare.overall] || OVERALL.AMBER;

  return (
    <>
      <div role="status" className={`mt-5 rounded-md border-l-4 px-4 py-4 ${tone}`}>
        <StatusBadge status={compare.overall} />
        <p className="mt-2 font-print text-xl font-bold">{sentence}</p>
      </div>

      <h2 className="mt-8 font-print text-xl font-bold">Prescription lines</h2>
      <div className="mt-3 space-y-5">
        {compare.results.map((r) => (
          <RxLineCard key={r.line_id} line={lineById[r.line_id]} result={r} pack={packById[r.pack_id]} />
        ))}
      </div>

      {compare.extra_packs.length > 0 && (
        <>
          <h2 className="mt-8 font-print text-xl font-bold">Packs not on the prescription</h2>
          <div className="mt-3 space-y-5">
            {compare.extra_packs.map((x) =>
              packById[x.pack_id] ? (
                <ResultCard key={x.pack_id} pack={packById[x.pack_id]} status={x.status} reason={x.reason} />
              ) : null,
            )}
          </div>
        </>
      )}

      <section className="mt-8 rounded-lg border border-rule bg-sheet p-4" aria-label="Schedule">
        <h2 className="font-print text-xl font-bold">Schedule</h2>
        <p lang="ur" dir="rtl" className="urdu mt-2 whitespace-pre-line text-lg">{compare.urdu_summary}</p>
        <AudioButton checkId={check.check_id} />
        <p className="mt-3 whitespace-pre-line text-sm text-ink-soft">{compare.english_summary}</p>
      </section>
    </>
  );
}

function PacksView({ packs }) {
  return (
    <>
      <p className="mt-1 text-ink-soft">
        {packs.length} {packs.length === 1 ? "pack" : "packs"} found. Check each card against the box in your hand.
      </p>
      {packs.length === 0 ? (
        <p className="mt-6 rounded-md bg-sheet px-4 py-6 ring-1 ring-rule">
          No medicine pack was found in the photos. Take a closer photo of the side with the batch and expiry.
        </p>
      ) : (
        <div className="mt-6 space-y-5">
          {packs.map((p) => (
            <ResultCard key={p.id} pack={p} />
          ))}
        </div>
      )}
    </>
  );
}
