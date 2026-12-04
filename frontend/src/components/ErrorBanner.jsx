import Notice from "./Notice.jsx";
import { useLang } from "../i18n/lang.jsx";

// Friendly banner for backend errors and "backend unreachable". The hint under the message says what to do.
const HINTED = new Set([
  "network",
  "gemini_busy",
  "quota_exhausted",
  "validation",
  "gemini_timeout",
  "gemini_setup",
  "gemini_unreachable",
  "bad_file",
  "drap_unreachable",
  "duplicate",
]);

export default function ErrorBanner({ error, onDismiss }) {
  const { t } = useLang();
  if (!error) return null;
  const hint = HINTED.has(error.error) ? t(`hint.${error.error}`) : null;
  // Fixed wording for some errors, whatever detail the backend sent.
  const title = error.error === "quota_exhausted" ? t("msg.quota_exhausted") : error.detail;
  return (
    <Notice
      tone="red"
      className="mb-5"
      title={title}
      action={
        onDismiss && (
          <button type="button" onClick={onDismiss} className="shrink-0 text-sm text-muted underline">
            {t("error.close")}
          </button>
        )
      }
    >
      {hint}
    </Notice>
  );
}
