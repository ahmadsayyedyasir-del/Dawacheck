import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { translate } from "./strings.js";

// English by default. Components outside the provider (unit tests) also get English.
const LangContext = createContext({ lang: "en", setLang: () => {}, t: (k, v) => translate("en", k, v) });

export function LangProvider({ children, initial = "en" }) {
  const [lang, setLang] = useState(initial);

  // The whole page flips: <html dir="rtl" lang="ur">. Batch numbers and dates opt back into LTR (see Mono).
  useEffect(() => {
    const html = document.documentElement;
    html.lang = lang;
    html.dir = lang === "ur" ? "rtl" : "ltr";
  }, [lang]);

  const value = useMemo(() => ({ lang, setLang, t: (k, v) => translate(lang, k, v) }), [lang]);
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);

// Text copied off a pack (batch, expiry, alert number): monospace and always left-to-right, even in Urdu.
export function Mono({ children, className = "" }) {
  return (
    <span dir="ltr" className={`font-mono [unicode-bidi:isolate] ${className}`}>
      {children}
    </span>
  );
}

// English text from the backend inside an Urdu page keeps its own direction.
export function En({ children, as: Tag = "span", className = "" }) {
  return (
    <Tag lang="en" dir="ltr" className={`[unicode-bidi:isolate] ${className}`}>
      {children}
    </Tag>
  );
}
