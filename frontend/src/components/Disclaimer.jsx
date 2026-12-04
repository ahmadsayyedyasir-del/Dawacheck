import { useLang } from "../i18n/lang.jsx";

// The required disclaimer, in English and Urdu (SPEC safety rule 5), plus "Ask a pharmacist".
// Both languages are always shown, whatever the UI language is.
// `compact`: the short version printed at the foot of every result slip.
export const DISCLAIMER_EN = "Not medical advice. Confirm every medicine with a pharmacist.";
export const DISCLAIMER_UR = "یہ ایپ طبی مشورہ نہیں ہے۔ ہر دوا کی تصدیق فارماسسٹ سے کریں۔";

export default function Disclaimer({ compact = false }) {
  const { t } = useLang();
  if (compact) {
    return (
      <footer className="border-t border-dashed border-border bg-bg/60 px-4 py-2.5 text-sm text-muted sm:px-5">
        <p lang="en" dir="ltr">{DISCLAIMER_EN}</p>
        <p lang="ur" dir="rtl" className="urdu text-base text-text">
          {DISCLAIMER_UR}
        </p>
      </footer>
    );
  }
  return (
    <aside className="mt-12 border-t border-border pt-4 text-sm text-muted print-break-avoid" aria-label="Disclaimer">
      <p className="text-base font-semibold text-text">{t("ask")}</p>
      <p lang="en" dir="ltr" className="mt-1">{DISCLAIMER_EN}</p>
      <p lang="ur" dir="rtl" className="urdu mt-1 text-base text-text">
        {DISCLAIMER_UR}
      </p>
    </aside>
  );
}
