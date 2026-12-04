// Shown when the answer was replayed from the demo cache instead of calling Gemini.
export default function CachedBadge() {
  return (
    <span
      className="rounded-md border border-border bg-card px-2 py-0.5 font-mono text-xs text-muted"
      title="Saved answer, replayed without calling Gemini"
    >
      cached
    </span>
  );
}
