// Friendly banner for backend errors and "backend unreachable".
const HINTS = {
  network: "Start the backend (uvicorn on port 8000), then try again.",
  gemini_busy: "Wait a minute, then try again.",
  quota_exhausted: "Saved demo photos still work: their answers are replayed with a \"cached\" badge.",
  validation: "Check the prescription lines, then press \"Looks right\" again.",
  gemini_timeout: "Try again. A clear photo in good light reads faster.",
  gemini_setup: "Put a Gemini key from another Google project in backend/.env.",
  gemini_unreachable: "Check the internet connection, or turn on DEMO_CACHE=1 for saved answers.",
  bad_file: "Use JPEG, PNG or WebP photos under 5 MB.",
  drap_unreachable: "The saved alerts still work offline. Try again when you are online.",
  duplicate: "It is already in the list below.",
};

// Fixed wording for some errors, whatever detail the backend sent.
const MESSAGES = {
  quota_exhausted: "Gemini free quota is used up. Wait, use another API key, or use saved demo photos.",
};

export default function ErrorBanner({ error, onDismiss }) {
  if (!error) return null;
  const hint = HINTS[error.error];
  return (
    <div role="alert" className="mb-5 rounded-md border-l-4 border-red bg-red-wash px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold text-red">{MESSAGES[error.error] || error.detail}</p>
          {hint && <p className="mt-1 text-sm text-ink">{hint}</p>}
        </div>
        {onDismiss && (
          <button type="button" onClick={onDismiss} className="text-sm text-ink-soft underline">
            Close
          </button>
        )}
      </div>
    </div>
  );
}
