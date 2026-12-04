// A short banner with a status bar at its start: amber for "retake / check this", red for errors.
const TONE = {
  red: "border-red/40 border-s-red bg-red-wash",
  amber: "border-amber/50 border-s-amber bg-amber-wash",
  grey: "border-border border-s-grey bg-card",
};
const TITLE = { red: "text-red", amber: "text-amber-ink", grey: "text-text" };

export default function Notice({ tone = "amber", title, children, action, className = "mt-5" }) {
  return (
    <div role="alert" className={`${className} rounded-lg border border-s-[6px] px-4 py-3 ${TONE[tone]}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className={`font-semibold ${TITLE[tone]}`}>{title}</p>
          {children && <div className="mt-1 text-sm text-text">{children}</div>}
        </div>
        {action}
      </div>
    </div>
  );
}
