import { useEffect, useRef, useState } from "react";
import { useLang } from "../i18n/lang.jsx";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

// A large drop zone: click to pick (camera on phones) or drop photos on it. Each pick adds to the list,
// up to `max`. Thumbnails with a Remove button. `badge`: a small word next to the label ("Optional").
export default function UploadZone({ label, hint, badge, max, files, onChange, disabled, children }) {
  const { t } = useLang();
  const input = useRef(null);
  const [problem, setProblem] = useState("");
  const [previews, setPreviews] = useState([]);
  const [over, setOver] = useState(false);

  useEffect(() => {
    const urls = files.map((f) => URL.createObjectURL(f));
    setPreviews(urls);
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);

  function addFiles(picked) {
    const bad = picked.find((f) => !TYPES.includes(f.type) || f.size > MAX_BYTES || f.size === 0);
    if (bad) {
      setProblem(t("upload.bad", { name: bad.name }));
      return;
    }
    const next = [...files, ...picked];
    setProblem(next.length > max ? t("upload.tooMany", { max }) : "");
    onChange(next.slice(0, max));
  }

  function pick(event) {
    const picked = Array.from(event.target.files || []);
    event.target.value = "";
    if (picked.length) addFiles(picked);
  }

  function drop(event) {
    event.preventDefault();
    setOver(false);
    if (disabled || full) return;
    const picked = Array.from(event.dataTransfer?.files || []);
    if (picked.length) addFiles(picked);
  }

  const remove = (i) => {
    setProblem("");
    onChange(files.filter((_, j) => j !== i));
  };

  const full = files.length >= max;

  return (
    <section
      aria-label={label}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled && !full) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={
        "flex h-full flex-col rounded-lg border bg-card p-4 transition-colors sm:p-5 " +
        (over ? "border-primary bg-soft/40" : "border-border")
      }
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-xl font-semibold sm:text-2xl">
          {label}
          {badge && <span className="ms-2 align-middle text-sm font-medium text-muted">{badge}</span>}
        </h2>
        <span className="shrink-0 text-sm text-muted">{t("upload.count", { n: files.length, max })}</span>
      </div>
      {hint && <p className="mt-1 text-muted">{hint}</p>}

      <ul className={`mt-4 grid flex-1 gap-3 ${max > 1 ? "grid-cols-2" : "grid-cols-1"}`}>
        {previews.map((url, i) => (
          <li key={url} className="relative overflow-hidden rounded-lg border border-border bg-bg">
            <img
              src={url}
              alt={t("upload.alt", { label, n: i + 1 })}
              className={`w-full object-cover ${max > 1 ? "aspect-[4/3]" : "aspect-[4/3] max-h-72"}`}
            />
            <button
              type="button"
              onClick={() => remove(i)}
              disabled={disabled}
              aria-label={t("upload.removeLabel", { label, n: i + 1 })}
              className="absolute end-2 top-2 rounded-md border border-border bg-card px-3 py-1.5 text-sm font-semibold text-text hover:border-red hover:text-red"
            >
              {t("upload.remove")}
            </button>
          </li>
        ))}
        {!full && (
          <li className={files.length === 0 && max > 1 ? "col-span-2" : ""}>
            <button
              type="button"
              onClick={() => input.current?.click()}
              disabled={disabled}
              className={
                "flex h-full w-full flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed border-border bg-bg px-3 text-center font-semibold text-primary hover:border-primary hover:bg-soft/40 disabled:opacity-50 " +
                (files.length === 0 ? "min-h-48" : "min-h-32")
              }
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="size-7" fill="none" stroke="currentColor" strokeWidth="1.6">
                <path d="M4 8h3l1.5-2h7L17 8h3v11H4z" strokeLinejoin="round" />
                <circle cx="12" cy="13" r="3.5" />
              </svg>
              {files.length === 0 ? t("upload.add") : t("upload.addAnother")}
              <span className="hidden text-sm font-normal text-muted md:block">{t("upload.drop")}</span>
            </button>
          </li>
        )}
      </ul>

      {children}

      <input
        ref={input}
        type="file"
        accept="image/*"
        capture="environment"
        multiple={max > 1}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={pick}
      />
      {problem && (
        <p role="alert" className="mt-2 text-sm font-semibold text-amber-ink">
          {problem}
        </p>
      )}
    </section>
  );
}
