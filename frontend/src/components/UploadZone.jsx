import { useEffect, useRef, useState } from "react";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

// Pick up to `max` photos (camera on phones). Each pick adds to the list.
export default function UploadZone({ label, hint, max, files, onChange, disabled }) {
  const input = useRef(null);
  const [problem, setProblem] = useState("");
  const [previews, setPreviews] = useState([]);

  useEffect(() => {
    const urls = files.map((f) => URL.createObjectURL(f));
    setPreviews(urls);
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);

  function add(event) {
    const picked = Array.from(event.target.files || []);
    event.target.value = "";
    const bad = picked.find((f) => !TYPES.includes(f.type) || f.size > MAX_BYTES || f.size === 0);
    if (bad) {
      setProblem(`${bad.name} can't be used. Use a JPEG, PNG or WebP photo under 5 MB.`);
      return;
    }
    const next = [...files, ...picked];
    setProblem(next.length > max ? `Only ${max} photos fit in one check. The first ${max} were kept.` : "");
    onChange(next.slice(0, max));
  }

  const remove = (i) => {
    setProblem("");
    onChange(files.filter((_, j) => j !== i));
  };

  const full = files.length >= max;

  return (
    <section aria-label={label}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-print text-xl font-bold">{label}</h2>
        <span className="text-sm text-ink-soft">
          {files.length} of {max} photos
        </span>
      </div>
      {hint && <p className="mt-1 text-sm text-ink-soft">{hint}</p>}

      <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {previews.map((url, i) => (
          <li key={url} className="relative overflow-hidden rounded-md border border-rule bg-sheet">
            <img src={url} alt={`${label} photo ${i + 1}`} className="aspect-square w-full object-cover" />
            <button
              type="button"
              onClick={() => remove(i)}
              disabled={disabled}
              className="absolute right-1 top-1 rounded bg-sheet/90 px-3 py-1.5 text-sm font-semibold text-ink shadow-sm"
            >
              Remove
            </button>
          </li>
        ))}
        {!full && (
                    <li className="col-span-2 sm:col-span-1">
            <button
              type="button"
              onClick={() => input.current?.click()}
              disabled={disabled}
              className="flex min-h-[7rem] w-full flex-col sm:aspect-square items-center justify-center gap-1 rounded-md border-2 border-dashed border-ink/30 bg-sheet text-center text-sm text-ink hover:border-ink disabled:opacity-50"
            >
              <span aria-hidden="true" className="font-print text-3xl leading-none">+</span>
              {files.length === 0 ? "Take or add a photo" : "Add another"}
            </button>
          </li>
        )}
      </ul>

      <input
        ref={input}
        type="file"
        accept="image/*"
        capture="environment"
        multiple={max > 1}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={add}
      />
      {problem && <p className="mt-2 text-sm font-semibold text-amber">{problem}</p>}
    </section>
  );
}
