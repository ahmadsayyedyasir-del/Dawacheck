import { useState } from "react";
import { createCheck, uploadPacks, uploadPrescription } from "../api.js";
import UploadZone from "../components/UploadZone.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import Disclaimer from "../components/Disclaimer.jsx";

const ISSUE = { blur: "blurry", glare: "shiny (glare)", cropped: "cut off", not_medicine: "not a prescription" };

// With a prescription photo: read it first, then ConfirmRx (packs are sent after "Looks right").
// Without one: packs only, pack cards (no overall verdict, because only compare decides that).
export default function NewCheck({ onResults, onDraft }) {
  const [rx, setRx] = useState([]);
  const [packs, setPacks] = useState([]);
  const [rxRetake, setRxRetake] = useState(null); // image_issue of the prescription photo
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [retake, setRetake] = useState(null); // pack response with image_issue != none

  async function check() {
    setBusy(true);
    setError(null);
    setRetake(null);
    setRxRetake(null);
    const created = await createCheck();
    if (created.error) return fail(created);
    if (rx.length) {
      const read = await uploadPrescription(created.check_id, rx[0]);
      setBusy(false);
      if (read.error) return setError(read);
      if (read.image_issue !== "none") return setRxRetake(read.image_issue);
      return onDraft({ checkId: created.check_id, lines: read.lines, cached: read.cached, packFiles: packs });
    }
    const res = await uploadPacks(created.check_id, packs);
    setBusy(false);
    if (res.error) return setError(res);
    if (res.image_issue !== "none") return setRetake(res);
    onResults({ mode: "packs", ...res });
  }

  function fail(res) {
    setBusy(false);
    setError(res);
  }

  const ready = rx.length > 0 || packs.length > 0;
  const label = busy
    ? rx.length ? "Reading the prescription…" : "Reading the packs…"
    : rx.length ? "Read the prescription" : packs.length ? `Check ${packs.length} ${packs.length === 1 ? "pack" : "packs"}` : "Check packs";

  return (
    <div>
      <h1 className="font-print text-3xl font-bold leading-tight sm:text-4xl">Check your medicines</h1>
      <p className="mt-2 max-w-prose text-ink-soft">
        Add the prescription and a photo of each pack where the batch number and expiry date are printed. We compare
        them, check the batch against DRAP alerts and read the expiry date.
      </p>

      <div className="mt-6">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {retake && (
          <div role="alert" className="mb-5 rounded-md border-l-4 border-amber bg-amber-wash px-4 py-3">
            <p className="font-semibold text-amber">Retake the photo: the batch or expiry is hard to read.</p>
            {retake.retake_advice && <p className="mt-1 text-sm">{retake.retake_advice}</p>}
            <button type="button" onClick={() => onResults({ mode: "packs", ...retake })} className="mt-2 py-2 text-sm underline">
              See what we could read
            </button>
          </div>
        )}

        {rxRetake && (
          <div role="alert" className="mb-5 rounded-md border-l-4 border-amber bg-amber-wash px-4 py-3">
            <p className="font-semibold text-amber">
              Retake the prescription photo: it looks {ISSUE[rxRetake] || "hard to read"}.
            </p>
            <p className="mt-1 text-sm">Lay the paper flat in good light and fill the frame with the writing.</p>
          </div>
        )}

        <UploadZone
          label="Prescription"
          hint="1 photo of the whole prescription. Optional: without it we only check the packs."
          max={1}
          files={rx}
          onChange={setRx}
          disabled={busy}
        />

        <div className="mt-8" />
        <UploadZone
          label="Medicines"
          hint="1 to 4 photos, one pack per photo is clearest."
          max={4}
          files={packs}
          onChange={setPacks}
          disabled={busy}
        />

        <p className="mt-4 rounded-md bg-sheet px-4 py-3 text-sm ring-1 ring-rule">
          Tilt the pack so the light doesn't shine on the batch and expiry.
        </p>

        <button
          type="button"
          onClick={check}
          disabled={busy || !ready}
          className="mt-6 w-full rounded-md bg-ink px-5 py-3.5 font-print text-lg font-bold text-sheet disabled:cursor-not-allowed disabled:opacity-40 sm:w-auto"
        >
          {label}
        </button>
        {busy && (
          <p className="mt-2 text-sm text-ink-soft" aria-live="polite">
            This can take up to a minute.
          </p>
        )}
      </div>

      <Disclaimer />
    </div>
  );
}
